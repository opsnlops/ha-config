"""Offline checks. Run from the repository root with PyYAML installed."""
import json
from pathlib import Path
import tempfile
import unittest

import yaml

from zigbee2mqtt import preview_house as house


class HouseScenes(unittest.TestCase):
    def test_installed_scripts_match_yaml(self):
        scripts = yaml.safe_load(Path("scripts.yaml").read_text())
        ids = house.scene_ids()
        self.assertEqual(set(ids.values()), set(range(10, 27)))
        for slug, slot in ids.items():
            with self.subTest(slug=slug):
                scene, fade = house.read_scene(Path("scenes", slug + ".yaml"))
                script = scripts[slug + "_scene"]
                plan = house.preview(slug, slot, scene, script, fade=fade)
                self.assertEqual(plan["proposed_script"], script)
                outside = slug in {"at_sunrise", "at_sunset", "sleepy_time"}
                name = "outside_lights" if outside else "house_scenes"
                writes = plan["proposed_device_entries"]
                targets = house.members(outside)
                self.assertEqual(set(writes), {
                    f"{bridge}/{device}/{ep}/set"
                    for key in scene["entities"] if key in targets
                    for bridge, device, ep in targets[key]
                })
                bridges = {topic.split("/")[0] for topic in writes}
                for key, devices in targets.items():
                    if key in scene["entities"]:
                        for bridge, device, ep in devices:
                            entry = writes[f"{bridge}/{device}/{ep}/set"]["scene_add"]
                            self.assertEqual(entry["transition"], 0 if key.startswith("switch.") else fade)
                if outside:
                    self.assertEqual(bridges, {"z2m-west"})
                for entry in writes.values():
                    payload = entry["scene_add"]
                    self.assertEqual(payload["ID"], slot)
                    self.assertEqual(payload["group_id"], 2 if outside else 40)
                expected = set(scene["entities"]) - targets.keys() - {
                    "light.office_filing_cabinet_light"
                }
                for call in script["sequence"][0]["parallel"]:
                    data = call["data"]
                    if call["action"] == "scene.apply":
                        self.assertEqual(data["transition"], fade)
                        self.assertEqual(set(data["entities"]), expected)
                        expected.clear()
                    else:
                        self.assertEqual(call["action"], "mqtt.publish")
                        bridge, group, suffix = data["topic"].split("/")
                        bridges.remove(bridge)
                        self.assertEqual((group, suffix), (name, "set"))
                        self.assertIs(data["retain"], False)
                        self.assertEqual(json.loads(data["payload"]), {"scene_recall": slot})
                self.assertFalse(expected or bridges)

    def test_custom_fade_drives_both_branches(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "good_morning.yaml"
            lines = Path("scenes/good_morning.yaml").read_text().splitlines()
            for duration in (0, 7, 45):
                lines[1] = f"# Fade seconds: {duration}"
                path.write_text("\n".join(lines))
                scene, fade = house.read_scene(path)
                result = house.preview("good_morning", 12, scene, {}, fade=fade)
                writes = result["proposed_device_entries"]
                self.assertEqual(writes["z2m-west/Pink Lamp/11/set"]["scene_add"]["transition"], duration)
                self.assertEqual(result["proposed_script"]["sequence"][0]["parallel"][-1]["data"]["transition"], duration)

    def test_invalid_fade_is_not_silently_defaulted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.yaml"
            for value in ("", "-1", "0.5", "6554", "two", "2\n# Fade seconds: 3"):
                path.write_text(f"# ID\n# Fade seconds: {value}\n")
                with self.assertRaisesRegex(ValueError, "Fade seconds"):
                    house.read_scene(path)
            path.write_text("# ID\nname: missing\n")
            with self.assertRaises(ValueError):
                house.read_scene(path)

    def test_invalid_or_duplicate_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for slug in house.HOUSE_FILES:
                path = Path("scenes", slug + ".yaml")
                (folder / path.name).write_text(path.read_text().splitlines()[0])
            self.assertEqual(house.scene_ids(folder), house.scene_ids())
            for slot in (1, 10, 27):
                (folder / "low_key.yaml").write_text(
                    f"# Zigbee scene ID {slot} for house_scenes on each bridge"
                )
                with self.assertRaises(ValueError):
                    house.scene_ids(folder)

    def test_power_levels_and_unsupported_effect(self):
        for level, expected in [(1, 1), (180, 179), (255, 254)]:
            entry = house.translate("light.test", {"state": "on", "brightness": level})
            self.assertEqual(entry["brightness"], expected)
        self.assertEqual(house.translate("light.test", {"state": "off", "brightness": 55}),
                         {"state": "OFF"})
        with self.assertRaises(ValueError):
            house.translate("light.test", {"state": "on", "effect": "candle"})
