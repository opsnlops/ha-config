"""Read-only house scene planner. Requires PyYAML. Run from ha-config:
python3 zigbee2mqtt/preview_house.py > preview.json
Uses the embedded inventory snapshot. Never publishes, installs or changes anything.
"""
from pathlib import Path
import json
import re
import yaml

HOUSE_FILES = (
    "normal_evening", "low_key", "good_morning", "lazy_afternoon",
    "at_sunrise", "at_sunset", "away_from_home", "clean_all_the_things",
    "cooking_time", "goodnight", "kitchen_cleanup", "making_time", "movie_time",
    "shower_time", "sleepy_time", "up_late", "work_at_home",
)
OUTSIDE = {"at_sunrise", "at_sunset", "sleepy_time"}


def read_scene(path):
    """The fade is metadata for the compiler. HA ignores YAML comments."""
    source = path.read_text()
    lines = source.splitlines()
    markers = [line for line in lines if line.strip().lower().startswith("# fade seconds")]
    match = re.fullmatch(r"# Fade seconds: ([0-9]{1,4})", lines[1].strip() if len(lines) > 1 else "")
    if len(markers) != 1 or not match or int(match[1]) > 6553:
        raise ValueError(f"{path} needs exactly one '# Fade seconds: N' on line 2 (0–6553 whole seconds)")
    return yaml.safe_load(source), int(match[1])


def scene_ids(folder=Path("scenes")):
    """Read stable IDs from YAML comments. Never infer an ID from file order."""
    ids = {}
    owners = {}
    for path in sorted(folder.glob("*.yaml")):
        lines = path.read_text().splitlines()
        markers = [s for s in lines if s.strip().startswith("# Zigbee scene ID")]
        if not markers and path.stem not in HOUSE_FILES:
            continue
        group_name = "outside_lights" if path.stem in OUTSIDE else "house_scenes"
        match = re.fullmatch(rf"# Zigbee scene ID (1[0-9]|2[0-6]) for {group_name} on each bridge",
                             lines[0].strip() if lines else "")
        if not match or len(markers) != 1:
            raise ValueError(f"{path} needs exactly one first-line ID from 10 to 26 for {group_name}")
        slot = int(match[1])
        if slot in owners:
            raise ValueError(f"Duplicate scene ID {slot} in {path} and {owners[slot]}")
        ids[path.stem] = slot
        owners[slot] = path
    missing = set(HOUSE_FILES) - ids.keys()
    if missing:
        raise ValueError(f"Missing scene files: {sorted(missing)}")
    return {slug: ids[slug] for slug in HOUSE_FILES}

GROUP_ID = 40
GROUP_NAME = "house_scenes"
# HA id, bridge, device, model, scene endpoints, existing groups from the inventory.
INVENTORY = [
    ["light.beaky_light","z2m-west","Beaky Light","LCT024",[11],[1]],
    ["light.bedroom_dresser_left_lamp","z2m-a","Bedroom Dresser Left Lamp","LCA005",[11],[1]],
    ["light.bedroom_dresser_left_lantern","z2m-a","Bedroom Dresser Left Lantern","LCE001",[11],[1]],
    ["light.bedroom_dresser_right_lamp","z2m-a","Bedroom Dresser Right Lamp","LCA005",[11],[1]],
    ["light.bedroom_dresser_right_lantern","z2m-a","Bedroom Dresser Right Lantern","LCE001",[11],[1]],
    ["light.bedroom_left_nightstand_lamp","z2m-a","Bedroom Left Nightstand Lamp","LCT007",[11],[1]],
    ["light.bedroom_right_nightstand_lamp","z2m-a","Bedroom Right Nightstand Lamp","LCT014",[11],[1]],
    ["light.bedroom_window_light","z2m-a","Bedroom Window Light","LCB001",[11],[1]],
    ["light.bird_light","z2m-west","Bird Light","LTA007",[11],[1]],
    ["light.blue_lamp","z2m-west","Blue Lamp","LCA005",[11],[1]],
    ["light.bunny_s_bathroom_bathtub_light_1","z2m-c","Bunny's Bathroom Bathtub Light 1","LCD007",[11],[3]],
    ["light.bunny_s_bathroom_bathtub_light_2","z2m-c","Bunny's Bathroom Bathtub Light 2","LCD007",[11],[3]],
    ["light.bunny_s_bathroom_door_light","z2m-c","Bunny's Bathroom Door Light","LCD007",[11],[3]],
    ["light.bunny_s_bathroom_light_1","z2m-c","Bunny's Bathroom Light 1","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_light_2","z2m-c","Bunny's Bathroom Light 2","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_light_3","z2m-c","Bunny's Bathroom Light 3","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_light_4","z2m-c","Bunny's Bathroom Light 4","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_light_5","z2m-c","Bunny's Bathroom Light 5","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_light_6","z2m-c","Bunny's Bathroom Light 6","LCA005",[11],[3,5]],
    ["light.bunny_s_bathroom_nightlight","z2m-c","Bunny's Bathroom Nightlight","LCD005",[11],[3,4]],
    ["light.bunny_s_bathroom_shower_light_1","z2m-c","Bunny's Bathroom Shower Light 1","LCD007",[11],[3]],
    ["light.bunny_s_bathroom_shower_light_2","z2m-c","Bunny's Bathroom Shower Light 2","LCD007",[11],[3]],
    ["light.bunny_s_bathroom_shower_niche_light","z2m-c","Bunny's Bathroom Shower Niche Light","VZM31-SN",[1,2,3],[]],
    ["light.bunnys_room_fairy_lights","z2m-a","Bunnys Room Fairy Lights","DG3HL",[1],[1]],
    ["light.entryway_lights","z2m-a","Entryway Lights","VZM31-SN",[1,2,3],[]],
    ["light.family_room_floor_lamp","z2m-west","Family Room Floor Lamp 1","LCA007",[11],[1,3]],
    ["light.family_room_floor_lamp","z2m-west","Family Room Floor Lamp 2","LCA007",[11],[1,3]],
    ["light.family_room_sofa","z2m-west","Family Room Sofa","LST002",[11],[1]],
    ["light.family_room_tv_backlighting","z2m-west","Family Room TV Backlighting","LST002",[11],[1]],
    ["light.guest_room_left_lamp","z2m-c","Guest Room Left Lamp","LCA005",[11],[]],
    ["light.guest_room_right_lamp","z2m-c","Guest Room Right Lamp","LCA005",[11],[]],
    ["light.kitchen_cooktop_north","z2m-west","Kitchen Cooktop North","LCB001",[11],[4]],
    ["light.kitchen_cooktop_south","z2m-west","Kitchen Cooktop South","LCB001",[11],[4]],
    ["light.kitchen_counter_light_1","z2m-west","Kitchen Counter Light 1","LCD002",[11],[4]],
    ["light.kitchen_counter_light_2","z2m-west","Kitchen Counter Light 2","LCB001",[11],[4]],
    ["light.kitchen_counter_light_3","z2m-west","Kitchen Counter Light 3","LCB001",[11],[4]],
    ["light.kitchen_counter_light_4","z2m-west","Kitchen Counter Light 4","LCB001",[11],[4]],
    ["light.kitchen_counter_light_5","z2m-west","Kitchen Counter Light 5","LCB001",[11],[4]],
    ["light.kitchen_over_fridge_light","z2m-west","Kitchen Over Fridge Light","LCB001",[11],[4]],
    ["light.kitchen_table","z2m-west","Kitchen Table","LCD007",[11],[4]],
    ["light.left_kitchen_window","z2m-west","Left Kitchen Window","LCD007",[11],[4]],
    ["light.office_desk_edge_light","z2m-c","Office Desk Edge Light","LCT007",[11],[2]],
    ["light.office_desk_light","z2m-c","Office Desk Light","LCT007",[11],[2]],
    ["light.office_filing_cabinet_light","z2m-c","Office Filing Cabinet Light","LCT007",[11],[2]],
    ["light.office_floor_light","z2m-c","Office Floor Light","LCT024",[11],[2]],
    ["light.office_overhead_doorway_light","z2m-c","Office Overhead Doorway Light","LCA005",[11],[2]],
    ["light.office_overhead_over_desk_light","z2m-c","Office Overhead Over Desk Light","LCA005",[11],[2]],
    ["light.over_fireplace","z2m-west","Over Fireplace","LCB001",[11],[1]],
    ["light.pink_lamp","z2m-west","Pink Lamp","LCA003",[11],[1]],
    ["light.purple_lamp","z2m-west","Purple Lamp","LCA003",[11],[1]],
    ["light.rabbit_lamp","z2m-west","Rabbit Lamp","LCE001",[11],[1]],
    ["light.right_kitchen_window","z2m-west","Right Kitchen Window","LCD007",[11],[4]],
    ["light.temp_office_lamp","z2m-west","Temp Office Lamp","LCA005",[11],[1]],
    ["light.workshop_lamp","z2m-c","Workshop Lamp","LCA003",[11],[1]],
    ["light.workshop_left_light","z2m-c","Workshop Left Light","LCA005",[11],[1]],
    ["light.workshop_right_light","z2m-c","Workshop Right Light","LCA005",[11],[1]],
    ["light.workshop_stairs","z2m-c","Workshop Stairs","LCA007",[11],[1]],
    ["light.yellow_lamp","z2m-west","Yellow Lamp","LCT016",[11],[1]],
    ["switch.christmas_tree","z2m-a","Christmas Tree","LOM004",[11],[]],
    ["switch.guest_room_stars","z2m-c","Guest Room Stars","LOM004",[11],[]],
    ["switch.hallway_bathroom_stars","z2m-c","Hallway Bathroom Stars","LOM004",[11],[]],
    ["switch.lava_lamp","z2m-c","Lava Lamp","LOM004",[11],[]],
    ["switch.office_stars","z2m-c","Office Stars","LOM004",[11],[2]],
    ["switch.workshop_fairy_lights","z2m-c","Workshop Fairy Lights","LOM004",[11],[1]],
]
OUTDOOR_INVENTORY = [
    ["light.back_corner_light","z2m-west","Back Corner Light","LCT014",[11],[2]],
    ["light.back_door_light","z2m-west","Back Door Light","LCA007",[11],[2]],
    ["light.back_patio_east","z2m-west","Back Patio East","LCT014",[11],[2]],
    ["light.back_patio_west","z2m-west","Back Patio West","LCT007",[11],[2]],
    ["light.front_door_light","z2m-west","Front Door Light","LCA003",[11],[2]],
    ["light.carport_light","z2m-west","Carport Light","LCA009",[11],[2]],
    ["light.outside_driveway_marker_light","z2m-west","Outside Driveway Marker Light","1745730V7",[11],[2]],
    ["light.outside_japanese_maple_light","z2m-west","Outside Japanese Maple Light","1745730V7",[11],[2]],
    ["light.outside_maple_tree_uplight","z2m-west","Outside Maple Tree Uplight","1741730V7",[11],[2]],
    ["light.outside_big_trees_uplight_1","z2m-west","Outside Big Trees Uplight 1","1746230V7",[11],[2]],
    ["light.bedroom_door_light","z2m-west","Bedroom Door Light","LCA007",[11],[2]],
    ["light.outside_driveway_hillside_light_1","z2m-west","Outside Driveway Hillside Light 1","1745730V7",[11],[2]],
    ["light.outside_driveway_hillside_light_2","z2m-west","Outside Driveway Hillside Light 2","1745730V7",[11],[2]],
]


def members(outdoor=False):
    targets = {}
    for key, bridge, name, model, endpoints, _ in (OUTDOOR_INVENTORY if outdoor else INVENTORY):
        if model == "VZM31-SN" or key == "light.office_filing_cabinet_light":
            continue
        if len(endpoints) != 1:
            raise ValueError("Unresolved endpoint " + key)
        targets.setdefault(key, []).append((bridge,name,endpoints[0]))
    return targets

def translate(key, values):
    state = values["state"].upper()
    # Goodnight carries old color and level snapshots even for lights being turned off.
    if state == "OFF" and set(values) <= {"state", "brightness", "xy_color", "color_temp"}:
        return {"state": "OFF"}
    if values.get("color_mode") == "color_temp" and "color_temp" in values:
        values = {k: v for k, v in values.items() if k != "color_mode"}
    if state != "ON" or set(values) - {"state", "brightness", "brightness_pct", "xy_color", "color_temp"}:
        raise ValueError(f"Check unsupported attributes for {key}: {values}")
    out = {"state": state}
    if "brightness_pct" in values:
        if "brightness" in values or not 0 < values["brightness_pct"] <= 100:
            raise ValueError(key)
        out["brightness"] = max(1, round(values["brightness_pct"] * 254 / 100))
    elif "brightness" in values:
        level = values["brightness"]
        if type(level) is not int or not 1 <= level <= 255:
            raise ValueError(key)
        # HA's MQTT light scales 1..255 onto 1..254.
        out["brightness"] = round(1 + (level-1) * 253/254)
    if "xy_color" in values:
        x, y = values["xy_color"]
        if not (0 <= x <= 1 and 0 < y <= 1 and x + y <= 1.001) or "fairy" in key:
            raise ValueError(key)
        out["color"] = {"x": x, "y": y}
    if "color_temp" in values:
        if "xy_color" in values or not 1 <= values["color_temp"] <= 500:
            raise ValueError(key)
        out["color_temp"] = values["color_temp"]
    return out

def preview(slug, slot, scene, script, *, fade):
    outside = slug in OUTSIDE
    group_id, group_name = (2, "outside_lights") if outside else (GROUP_ID, GROUP_NAME)
    rest = dict(scene["entities"])
    # Broken and omitted from the active house groups at April's request.
    rest.pop("light.office_filing_cabinet_light", None)
    original, *extras = script.get("sequence", [{"entity_id": "scene." + slug}])
    if "parallel" not in original and original.get("entity_id") != "scene." + slug:
        raise ValueError("Review changed script " + slug)
    writes = {}
    leave_unchanged = []
    counts = {}
    for key, devices in members(outside).items():
        if key not in rest:
            leave_unchanged += [f"{bridge}/{name}/{ep}" for bridge,name,ep in devices]
            continue
        settings = translate(key, rest.pop(key))
        for bridge, name, ep in devices:
            counts[bridge] = counts.get(bridge,0) + 1
            topic = f"{bridge}/{name}/{ep}/set"
            if topic in writes:
                raise ValueError("Duplicate target " + topic)
            writes[topic] = {"scene_add": {"group_id": group_id, "ID": slot, "name": scene["name"],
                "transition": 0 if key.startswith("switch.") else fade, **settings}}
    calls = [{"action":"mqtt.publish", "data":{"topic": f"{bridge}/{group_name}/set",
        "payload":json.dumps({"scene_recall":slot}), "retain":False}} for bridge in sorted(counts)]
    if rest:
        calls.append({"action":"scene.apply","data":{"entities":rest, "transition":fade}})
    # Keep the caller and side effects, including Normal Evening's WLED and strip actions.
    proposed = {**script,"sequence":[{"parallel":calls},*extras]}
    return {"target_counts":counts, "remaining_HA_entities":len(rest),
            "must_have_no_entry_for_this_slot":leave_unchanged,
            "proposed_device_entries":writes, "proposed_script":proposed}

def compile_scenes(root=Path(".")):
    """Use one source of timing and target data for previews and live comparisons."""
    scripts = yaml.safe_load((root / "scripts.yaml").read_text())
    for slug, slot in scene_ids(root / "scenes").items():
        scene, fade = read_scene(root / "scenes" / (slug + ".yaml"))
        key = slug + "_scene"
        script = scripts.get(key, {"alias": scene["name"]})
        yield slug, slot, scene["name"], script, preview(slug, slot, scene, script, fade=fade)


if __name__ == "__main__":
    plans = {slug + "_scene": plan for slug, _, _, _, plan in compile_scenes()}
    groups = {}
    for devices in members().values():
        for bridge,name,ep in devices:
            groups.setdefault(bridge,[]).append({"device":name,"endpoint":ep})
    outdoors = [{"device": name, "endpoint": ep} for devices in members(True).values()
                for bridge, name, ep in devices]
    print(json.dumps({"preview_only": True, "proposed_groups": {"name":GROUP_NAME, "id":GROUP_ID, "members":groups},
        "outside_group": {"name":"outside_lights","id":2,"members":{"z2m-west": outdoors}},
        "assumptions": ["No publishing or setup is performed. Do not install these scripts before provisioning.",
            "Verify group 40 on the indoor bridges and group 2 on West before writing. Keep room bindings intact.",
            "On edits, remove only previously managed entries for omitted targets. A missing target must remain unchanged.",
            "The native level estimate assumes an MQTT brightness scale of 254. Verify fades and color on real hardware.",
            "Each participating bridge gets one multicast. Non-Zigbee devices and two multi-endpoint switches remain with HA.",
            "The HA lantern automation starts orange candlelight on Low Key recall and waits for feedback before setting brightness.",
            "Keep the original HA scenes for rollback. No automatic failure recovery is included."],
        "plans": plans}, indent=2, ensure_ascii=False))
