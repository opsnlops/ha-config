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
                scene = yaml.safe_load(Path("scenes", slug + ".yaml").read_text())
                script = scripts[slug + "_scene"]
                plan = house.preview(slug, slot, scene, script)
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
