"""Inspect Zigbee scene tables and check a deployment against the house compiler."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import tempfile

import yaml

if __package__:
    from . import preview_house as house
    from .scene_color import conversion
    from .scene_report import render
else:
    import preview_house as house
    from scene_color import conversion
    from scene_report import render

ROOT = Path(__file__).resolve().parent.parent
BRIDGES = ("z2m-a", "z2m-c", "z2m-west")
GROUPS = {40: "house_scenes", 2: "outside_lights"}
MODELS = {(bridge, name): model for _, bridge, name, model, _, _ in
          house.INVENTORY + house.OUTDOOR_INVENTORY}


def plans():
    out = {}
    for slug, slot, name, script, plan in house.compile_scenes(ROOT):
        out[slug] = dict(slot=slot, group=2 if slug in house.OUTSIDE else 40,
                         name=name, action=plan["proposed_script"]["sequence"][0],
                         file_action=script.get("sequence", [None])[0], entries={
                             topic.removesuffix("/set"): data["scene_add"]
                             for topic, data in plan["proposed_device_entries"].items()})
    return out


def expected(bridge, selected):
    """Include omitted members so that stale entries cannot silently pass."""
    targets = defaultdict(dict)
    for gid in {p["group"] for p in selected.values()}:
        slots = sorted(p["slot"] for p in selected.values() if p["group"] == gid)
        for devices in house.members(gid == 2).values():
            for br, name, ep in devices:
                if br == bridge:
                    targets[name, ep][gid] = slots
    return targets


def inventory(bridge, devices, groups, selected, device, endpoint):
    by_name = {d["friendly_name"]: d for d in devices}
    names = {d["ieee_address"]: d["friendly_name"] for d in devices}
    targets = expected(bridge, selected)
    errors, group_names, labels = [], {}, {}
    if device:
        targets = {k: v for k, v in targets.items() if k[0] == device and endpoint in (None, k[1])}
        for ep, data in by_name.get(device, {}).get("endpoints", {}).items():
            if endpoint in (None, int(ep)) and "genScenes" in data["clusters"]["input"]:
                targets.setdefault((device, int(ep)), {})
        if not targets:
            errors.append(f"No scene-capable endpoint for {device}")
    for group in groups:
        gid = group["id"]
        group_names[str(gid)] = group["friendly_name"]
        for scene in group.get("scenes", []):
            labels[f"{gid}/{scene['id']}"] = scene["name"]
    for gid in {g for mapping in targets.values() for g in mapping}:
        group = next((g for g in groups if g["id"] == gid), None)
        if not group or group["friendly_name"] != GROUPS[gid]:
            errors.append(f"Expected group {gid} named {GROUPS[gid]}")
            continue
        members = {(names.get(m["ieee_address"], m["ieee_address"]), m["endpoint"])
                   for m in group["members"]}
        required = {key for key, mapping in targets.items() if gid in mapping}
        for name, ep in sorted(required - members):
            errors.append(f"{name}/{ep} missing from bridge group {gid}")
        if not device:
            for name, ep in sorted(members - required):
                errors.append(f"{name}/{ep} unexpected member of bridge group {gid}")
                targets[name, ep][gid] = sorted(p["slot"] for p in selected.values() if p["group"] == gid)
    jobs = []
    for (name, ep), mapping in sorted(targets.items()):
        d = by_name.get(name)
        if not d or "genScenes" not in d["endpoints"].get(str(ep), {}).get("clusters", {}).get("input", []):
            errors.append(f"{name}/{ep} missing device or Scenes cluster")
            continue
        jobs.append(dict(name=name, endpoint=ep, id=d["ieee_address"], groups=dict(mapping),
                         model=d.get("model_id")))
    return jobs, group_names, labels, errors


def capture(selected, scope):
    if __package__:
        from .scene_transport import connection, scan
    else:
        from scene_transport import connection, scan
    result = dict(version=1, captured=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  scope=scope, bridges={}, actions={}, errors=[])

    def collect(bridge):
        item = dict(rows=[], errors=[], groups={}, labels={})
        try:
            with connection() as ha:
                base = bridge + "/bridge/"
                if ha.retained(base + "state")["state"] != "online":
                    raise RuntimeError("Bridge offline")
                jobs, item["groups"], item["labels"], item["errors"] = inventory(
                    bridge, ha.retained(base + "devices"), ha.retained(base + "groups"),
                    selected, scope["device"], scope["endpoint"])
                for job in jobs:
                    job["dump"] = not scope["scene"]
                for row in scan(ha, bridge, jobs):
                    item["rows"].append(row)
        except Exception as error:
            item["errors"].append(str(error)[:350] or type(error).__name__)
        return item

    if not scope["device"]:
        try:
            with connection() as ha:
                for slug in selected:
                    try:
                        cfg = ha.call("script/config", entity_id=f"script.{slug}_scene")["config"]
                        result["actions"][slug] = cfg["sequence"][0]
                    except Exception as error:
                        result["errors"].append(f"{slug} HA script read failed: {error}")
        except Exception as error:
            result["errors"].append(f"HA script connection failed: {error}")
    with ThreadPoolExecutor(max_workers=len(scope["bridges"])) as pool:
        result["bridges"] = dict(zip(scope["bridges"], pool.map(collect, scope["bridges"])))
    return result


def decode(view):
    """Decode Hue's standard and extended ZCL scene fields, retaining raw views in JSON."""
    fields = {f["clstId"]: f["extField"] for f in view["extensionfieldsets"]}
    value = {"transition": view["transtime"]}
    if fields.get(6):
        value["state"] = {0: "OFF", 1: "ON"}.get(fields[6][0], "unknown")
    if fields.get(8):
        value["brightness"] = fields[8][0]
    color = fields.get(768, [])
    if len(color) >= 2 and any(color[:2]):
        value["color"] = {k: round(v / 65535, 6) for k, v in zip("xy", color)}
    if len(color) >= 8 and 0 < color[7] < 65535:
        value["color_temp"] = color[7]
    return value


def differences(goal, actual, converted=False):
    problems = []
    for key in ("state", "transition", "brightness", "color_temp"):
        if key not in goal:
            continue
        if key == "color_temp":
            if converted or abs(actual.get(key, -1000) - goal[key]) <= 2:
                continue
        elif actual.get(key) == goal[key]:
            continue
        problems.append(f"{key} expected {goal[key]}, got {actual.get(key, 'no field')}")
    if "color" in goal and not converted:
        if any(abs(actual.get("color", {}).get(k, -1) - goal["color"][k]) > .002 for k in "xy"):
            problems.append(f"expected XY {goal['color']['x']}, {goal['color']['y']}")
    return problems


def compare(snapshot, catalog):
    scope = snapshot["scope"]
    selected = {scope["scene"]: catalog[scope["scene"]]} if scope["scene"] else catalog
    managed = {(p["group"], p["slot"]): p for p in selected.values()}
    issues = list(snapshot["errors"])
    rows = []
    omitted = 0
    scripts = {}
    if not scope["device"]:
        for slug, plan in selected.items():
            scripts[slug] = []
            if plan["file_action"] != plan["action"]:
                scripts[slug].append("scripts.yaml differs from compiler")
            if snapshot["actions"].get(slug) != plan["action"]:
                scripts[slug].append("live HA action differs from compiler or unreadable")
            issues.extend(f"{slug}: {msg}" for msg in scripts[slug])
    for bridge in scope["bridges"]:
        info = snapshot["bridges"].get(bridge)
        if not info:
            issues.append(f"{bridge}: no bridge response")
            continue
        issues.extend(f"{bridge}: {e}" for e in info["errors"])
        wanted = expected(bridge, selected)
        if scope["device"]:
            wanted = {k: v for k, v in wanted.items() if k[0] == scope["device"]
                      and scope["endpoint"] in (None, k[1])}
        seen = set()
        for r in info["rows"]:
            key = r["name"], r["endpoint"]
            device = f"{bridge}/{key[0]}/{key[1]}"
            if key in seen:
                issues.append(device + " duplicate response")
                continue
            seen.add(key)
            issues.extend(f"{device}: {e}" for e in r["errors"])
            tables = {t["groupid"]: t for t in r["tables"]}
            required = wanted.get(key, {})
            groups = set(r.get("groups", []))
            for gid in required:
                if gid not in groups:
                    issues.append(f"{device}: missing device membership in group {gid}")
            requested = set(required)
            if not scope["scene"]:
                requested.update(groups | {0})
            for gid in requested - tables.keys():
                issues.append(f"{device}: group {gid} table unreadable")
            for gid, table in tables.items():
                present = set(table["scenelist"])
                ids = set(required.get(gid, []))
                ids.update(present if not scope["scene"] else
                           [slot for slot in present if (gid, slot) in managed])
                views = {v["sceneid"]: v for v in table["views"]}
                for slot in sorted(ids):
                    plan = managed.get((gid, slot))
                    goal = plan["entries"].get(device) if plan else None
                    view = views.get(slot)
                    actual = {}
                    problems = []
                    note = None
                    if slot not in present:
                        if not goal:
                            omitted += 1
                            continue
                        status = "missing"
                        problems.append("No entry in device scene table")
                    elif not view or (view.get("status"), view.get("groupid")) != (0, gid):
                        status = "unreadable"
                        problems.append("No valid scene view")
                    else:
                        actual = decode(view)
                        if not plan:
                            status = "unmanaged"
                        elif not goal:
                            status = "stale"
                            problems.append("YAML omits this endpoint")
                        else:
                            model = r.get("model", MODELS.get((bridge, key[0])))
                            note = conversion(goal, actual, model)
                            problems = differences(goal, actual, bool(note))
                            status = "mismatch" if problems else ("converted" if note else "match")
                    label = plan["name"] if plan else info["labels"].get(f"{gid}/{slot}")
                    rows.append(dict(bridge=bridge, device=key[0], endpoint=key[1],
                                     ieee=r["id"], group=gid, group_name=info["groups"].get(str(gid), ""),
                                     slot=slot, name=label or (view or {}).get("scenename") or f"Scene {slot}",
                                     capacity=table.get("capacity"), status=status, actual=actual,
                                     expected=goal, problems=problems, note=note))
        for name, ep in sorted(wanted.keys() - seen):
            issues.append(f"{bridge}/{name}/{ep}: no readback")
        if not seen:
            issues.append(f"{bridge}: no endpoints inspected")
    if not scope["bridges"]:
        issues.append("No bridges selected")
    ok = not issues and all(r["status"] in ("match", "converted", "unmanaged") for r in rows)
    return dict(ok=ok, rows=rows, issues=issues, omitted=omitted, scripts=scripts,
                counts=dict(Counter(r["status"] for r in rows)))


def describe(value):
    parts = [str(value.get("state", "—"))]
    if "brightness" in value:
        parts.append(f"level {value['brightness']}")
    if "color" in value:
        parts.append("XY {x:.4f}, {y:.4f}".format(**value["color"]))
    if "color_temp" in value and "color" not in value:
        parts.append(f"{value['color_temp']} mired")
    if "transition" in value:
        parts.append(f"{value['transition']} s")
    return " · ".join(parts)


def output(path, contents):
    with open(path, "w", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(contents)


def write_reports(snapshot, evidence, html):
    if evidence:
        output(evidence, json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")
    if html:
        output(html, render(snapshot))


def archive(snapshot):
    """Publish the pair together. A failed check is still the latest inspection."""
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    root = state / "ha-config" / "scene-reports"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    captured = datetime.fromisoformat(snapshot["captured"].replace("Z", "+00:00"))
    stamp = captured.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path(tempfile.mkdtemp(prefix=stamp + "-", dir=root))
    html, evidence = folder / "index.html", folder / "readback.json"
    write_reports(snapshot, evidence, html)
    link = root / ("." + folder.name)
    link.symlink_to(folder.name, target_is_directory=True)
    link.replace(root / "latest")
    print("Report", html)
    print("Readback", evidence)
    print("Latest", root / "latest/index.html")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choose = parser.add_mutually_exclusive_group(required=True)
    choose.add_argument("--scene", help="Verify a house scene by filename stem or ID")
    choose.add_argument("--device", help="Inspect all groups on a device by exact friendly name")
    choose.add_argument("--all", action="store_true", help="Inspect all house and outdoor endpoints")
    choose.add_argument("--post-deploy", action="store_true",
                        help="Run a full live check and archive HTML and JSON under ha-config/scene-reports")
    choose.add_argument("--from-json", type=Path, help="Recheck saved evidence offline against current YAML")
    parser.add_argument("--bridge", choices=BRIDGES, help="Required for --device, optional for --scene or --all")
    parser.add_argument("--endpoint", type=int, help="Restrict a device inspection to this endpoint")
    parser.add_argument("--json", type=Path, help="Write raw evidence and comparison")
    parser.add_argument("--html", type=Path, help="Write a standalone interactive report")
    args = parser.parse_args()
    if args.post_deploy and (args.bridge or args.json or args.html):
        parser.error("--post-deploy checks every bridge and chooses its own report paths")
    if args.device and not args.bridge:
        parser.error("--device needs --bridge")
    if args.endpoint is not None and not args.device:
        parser.error("--endpoint needs --device")
    if args.from_json and args.bridge:
        parser.error("Offline reports retain the original scope")
    if args.json and args.html and args.json.resolve() == args.html.resolve():
        parser.error("Choose different JSON and HTML paths")
    catalog = plans()
    if args.from_json:
        snapshot = json.loads(args.from_json.read_text())
        if snapshot["version"] != 1:
            parser.error("Unsupported snapshot version")
    else:
        slug = args.scene
        if slug is not None:
            slug = next((k for k, p in catalog.items() if slug in (k, str(p["slot"]))), None)
            if not slug:
                parser.error("Unknown scene. Choose from " + ", ".join(catalog))
        selected = {slug: catalog[slug]} if slug else catalog
        bridges = [b for b in BRIDGES if expected(b, selected)]
        if args.bridge:
            if not args.device and args.bridge not in bridges:
                parser.error("No such scene group on that bridge")
            bridges = [args.bridge]
        scope = dict(bridges=bridges, scene=slug, device=args.device, endpoint=args.endpoint)
        snapshot = capture(selected, scope)
    result = compare(snapshot, catalog)
    snapshot["comparison"] = result
    if args.post_deploy:
        archive(snapshot)
    else:
        write_reports(snapshot, args.json, args.html)
    scope = snapshot["scope"]
    print(snapshot["captured"], scope["device"] or scope["scene"] or "All scenes", ", ".join(scope["bridges"]))
    if scope["device"]:
        for bridge, info in snapshot["bridges"].items():
            for row in info["rows"]:
                for table in row["tables"]:
                    print(f"{bridge} EP {row['endpoint']} · group {table['groupid']} · "
                          f"{table['scenecount']} stored · {table.get('capacity', '?')} free")
    for error in result["issues"]:
        print("ERROR", error)
    for r in result["rows"]:
        if scope["device"] or r["problems"]:
            print(r["status"].upper(), f"{r['bridge']}/{r['device']}/{r['endpoint']}",
                  f"group {r['group']} · {r['slot']} {r['name']} · {r['capacity']} free",
                  describe(r["actual"]), r["note"] or "", *r["problems"])
    print("PASS" if result["ok"] else "FAIL", result["counts"], "verified omissions",
          result["omitted"], "HA scripts checked", len(result["scripts"]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, ImportError, yaml.YAMLError) as exc:
        sys.exit(f"Inspection incomplete: {exc}")
