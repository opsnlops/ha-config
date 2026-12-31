"""Try saved YAML edits on selected lights. Only --live sends commands."""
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
# Explicit opt-in. A light.* entity can also control a fan LED or thermostat display.
HA_LIGHTS = {
    "light.family_room_fairy_lights": "family_room",
    "light.family_room_window_table_lights": "family_room",
    "light.workshop_light_strip": "workshop",
    "light.workbench": "workshop",
    "light.workshop_shelf_lights": "workshop",
    "light.laundry_room_light": "laundry_room",
    "light.laundry_room_cabinet": "laundry_room",
    "light.hallway_light": "hallway",
    "light.hallway_bathroom_mirror_light": "hallway_bathroom",
    "light.half_bathroom_ceiling_light": "half_bathroom",
    "light.half_bathroom_vanity_light": "half_bathroom",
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

    def apply(self, ha):
        ha.call("call_service", domain="mqtt", service="publish", service_data={
            "topic": self.topic, "payload": json.dumps(self.payload, allow_nan=False),
            "retain": False})


@dataclass(frozen=True)
class HALight:
    entity_id: str
    service: str
    payload: dict

    @property
    def topic(self):
        return f"light.{self.service} {self.entity_id}"

    def apply(self, ha):
        ha.call("call_service", domain="light", service=self.service,
                service_data={"entity_id": self.entity_id, **self.payload})


def ha_light(key, values, fade):
    """Keep HA's native level and color units. Never pass targeting fields from YAML."""
    if not isinstance(values, dict) or values.get("state") not in ("on", "off"):
        raise ValueError(f'{key} needs a quoted "on" or "off" state')
    if values["state"] == "off":
        return HALight(key, "turn_off", {"transition": fade})
    colors = {"rgbw_color", "rgb_color", "hs_color", "xy_color", "color_temp_kelvin"}
    allowed = colors | {"state", "color_mode", "brightness", "brightness_pct", "effect"}
    if (values.keys() - allowed or len(values.keys() & colors) > 1
            or ("brightness" in values and "brightness_pct" in values)
            or values.get("effect", "Solid") != "Solid"):
        raise ValueError(f"Check unsupported preview attributes for {key}: {values}")
    data = {k: v for k, v in values.items() if k not in ("state", "color_mode")}
    return HALight(key, "turn_on", {"transition": fade, **data})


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
            br, gid = ROOMS.get(room, (None, None))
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
    for key, area in HA_LIGHTS.items():
        if key not in entities or (room and room != area) or (lights and key not in lights):
            continue
        missing.discard(key)
        selected.append(ha_light(key, entities[key], 0 if instant else fade))
    if missing:
        raise ValueError("No managed light in this scene for " + ", ".join(sorted(missing)))
    if not selected:
        raise ValueError(f"No managed lights in {slug} for this selection")
    if len({target.topic for target in selected}) != len(selected):
        raise ValueError("Duplicate endpoint in inventory")
    return selected


def preflight(ha, targets, room):
    """Resolve all targets before sending the first lighting command."""
    entities = {t.entity_id for t in targets if isinstance(t, HALight)}
    if entities:
        available = {s["entity_id"] for s in ha.call("get_states") if s["state"] in ("on", "off")}
        if entities - available:
            raise RuntimeError("Unavailable HA lights: " + ", ".join(sorted(entities - available)))
    zigbee = [t for t in targets if isinstance(t, Target)]
    for bridge in sorted({t.bridge for t in zigbee}):
        base = bridge + "/bridge/"
        if ha.retained(base + "state")["state"] != "online":
            raise RuntimeError(f"{bridge} offline")
        devices = {d["friendly_name"]: d for d in ha.retained(base + "devices")}
        gid = ROOMS[room][1] if room else None
        if gid:
            members = {(m["ieee_address"], m["endpoint"]) for g in ha.retained(base + "groups")
                       if g["id"] == gid for m in g["members"]}
        for target in zigbee:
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
            target.apply(ha)
        except Exception as exc:
            raise RuntimeError(f"{number} commands accepted, {target.topic} uncertain. "
                               f"Stopped before remaining lights. {exc}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("scene", choices=house.HOUSE_FILES)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--room", choices=sorted(ROOMS.keys() | set(HA_LIGHTS.values())))
    scope.add_argument("--light", action="append", help="Exact Z2M friendly name or HA entity ID. Repeatable.")
    scope.add_argument("--all-lights", action="store_true", help="Every managed light in this scene")
    parser.add_argument("--instant", action="store_true", help="Skip the YAML fade for this preview only")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check live inventory without publishing")
    mode.add_argument("--live", action="store_true", help="Change current lighting without storing a scene")
    args = parser.parse_args()
    targets = plan(args.scene, room=args.room, lights=args.light or (),
                   all_lights=args.all_lights, instant=args.instant)
    for target in targets:
        print(target.topic, json.dumps(target.payload, allow_nan=False))
    direct = sum(isinstance(t, HALight) for t in targets)
    counts = f"{len(targets) - direct} Zigbee + {direct} HA lights"
    if not (args.live or args.check):
        print(f"Dry run · {counts} · no changes")
        return
    if __package__:
        from .scene_transport import connection
    else:
        from scene_transport import connection
    with connection() as ha:
        preflight(ha, targets, args.room)
        if args.live:
            send(ha, targets)
            print(f"Sent to {counts} · check the room · no stored scene changes")
        else:
            print(f"Inventory checked · {counts} · no changes")


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, KeyError, RuntimeError, ImportError, yaml.YAMLError) as exc:
        sys.exit(f"Preview incomplete: {exc}")
