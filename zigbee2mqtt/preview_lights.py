"""Try saved YAML edits directly on selected Zigbee lights. Only --live sends commands."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import sys

import yaml

if __package__:
    from . import preview_house as house
else:
    import preview_house as house


SCENES = Path(__file__).resolve().parent.parent / "scenes"
# Room groups are local to each bridge. These select individual lights, never group topics.
ROOMS = {
    "bedroom": ("z2m-a", 1),
    "family_room": ("z2m-west", 1),
    "kitchen": ("z2m-west", 4),
    "bunnys_bathroom": ("z2m-c", 3),
    "vanity": ("z2m-c", 5),
    "office": ("z2m-c", 2),
    "workshop": ("z2m-c", 1),
    "outside": ("z2m-west", 2),
    "guest_room": ("z2m-c", None),  # The guest lamps have no dedicated room group.
}


@dataclass(frozen=True)
class Target:
    bridge: str
    name: str
    endpoint: int
    model: str
    payload: dict

    @property
    def topic(self):
        return f"{self.bridge}/{self.name}/{self.endpoint}/set"


def plan(slug, *, room=None, lights=(), all_lights=False, instant=False):
    if slug not in house.HOUSE_FILES or sum(map(bool, (room, lights, all_lights))) != 1:
        raise ValueError("Choose a compiled scene and one explicit scope")
    scene, fade = house.read_scene(SCENES / f"{slug}.yaml")
    entities = scene["entities"]
    outside = slug in house.OUTSIDE
    members = house.members(outside)
    selected = []
    missing = set(lights)
    for key, bridge, name, model, endpoints, groups in (
            house.OUTDOOR_INVENTORY if outside else house.INVENTORY):
        if key not in members or not key.startswith("light.") or key not in entities:
            continue
        if room:
            br, gid = ROOMS[room]
            if br != bridge or not (gid in groups if gid else key.startswith("light.guest_room_")):
                continue
        if lights:
            if name not in lights and key not in lights:
                continue
            missing.difference_update((key, name))
        values = entities[key]
        if not isinstance(values, dict) or not isinstance(values.get("state"), str):
            raise ValueError(f'{key} needs a quoted "on" or "off" state')
        payload = house.translate(key, values)
        payload["transition"] = 0 if instant else fade
        selected.append(Target(bridge, name, endpoints[0], model, payload))
    if missing:
        raise ValueError("No managed light in this scene for " + ", ".join(sorted(missing)))
    if not selected:
        raise ValueError(f"No managed Zigbee lights in {slug} for this selection")
    if len({target.topic for target in selected}) != len(selected):
        raise ValueError("Duplicate endpoint in inventory")
    return selected


def preflight(ha, targets, room):
    """Resolve every target on the live bridge before publishing the first command."""
    for bridge in sorted({t.bridge for t in targets}):
        base = bridge + "/bridge/"
        if ha.retained(base + "state")["state"] != "online":
            raise RuntimeError(f"{bridge} offline")
        devices = {d["friendly_name"]: d for d in ha.retained(base + "devices")}
        gid = ROOMS[room][1] if room else None
        if gid:
            members = {(m["ieee_address"], m["endpoint"]) for g in ha.retained(base + "groups")
                       if g["id"] == gid for m in g["members"]}
        for target in targets:
            if target.bridge != bridge:
                continue
            device = devices.get(target.name, {})
            ep = device.get("endpoints", {}).get(str(target.endpoint), {})
            clusters = ep.get("clusters", {}).get("input", [])
            if (device.get("model_id") != target.model or "genLevelCtrl" not in clusters
                    or "genOnOff" not in clusters or device.get("disabled")):
                raise RuntimeError(f"Check device, model and endpoint for {target.topic}")
            if gid and (device["ieee_address"], target.endpoint) not in members:
                raise RuntimeError(f"{target.name} missing from {bridge} group {gid}")


def send(ha, targets):
    for number, target in enumerate(targets):
        try:
            ha.call("call_service", domain="mqtt", service="publish", service_data={
                "topic": target.topic, "payload": json.dumps(target.payload, allow_nan=False),
                "retain": False})
        except Exception as exc:
            raise RuntimeError(f"{number} publishes accepted, {target.topic} uncertain. "
                               f"Stopped before remaining lights. {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("scene", choices=house.HOUSE_FILES)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--room", choices=ROOMS)
    scope.add_argument("--light", action="append", help="Exact Z2M friendly name or HA entity ID. Repeatable.")
    scope.add_argument("--all-lights", action="store_true", help="Every managed Zigbee light in this scene")
    parser.add_argument("--instant", action="store_true", help="Skip the YAML fade for this preview only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check live inventory without publishing")
    mode.add_argument("--live", action="store_true", help="Change current lighting without storing a scene")
    args = parser.parse_args()
    targets = plan(args.scene, room=args.room, lights=args.light or (),
                   all_lights=args.all_lights, instant=args.instant)
    for target in targets:
        print(target.topic, json.dumps(target.payload, allow_nan=False))
    if not (args.live or args.check):
        print(f"Dry run · {len(targets)} Zigbee lights · no changes")
        return
    if __package__:
        from .scene_transport import connection
    else:
        from scene_transport import connection
    with connection() as ha:
        preflight(ha, targets, args.room)
        if args.live:
            send(ha, targets)
            print(f"Published to {len(targets)} lights · check the room · no stored scene changes")
        else:
            print(f"Inventory checked · {len(targets)} Zigbee lights · no changes")


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, KeyError, RuntimeError, ImportError, yaml.YAMLError) as exc:
        sys.exit(f"Preview incomplete: {exc}")
