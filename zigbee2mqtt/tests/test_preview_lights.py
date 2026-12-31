"""Preview checks use fake MQTT and never send to a live broker."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from zigbee2mqtt import preview_lights as lights


class PreviewLightsTest(unittest.TestCase):
    def test_payloads_match_compiler_and_exclude_switches(self):
        for slug, _, _, _, compiled in lights.house.compile_scenes():
            with self.subTest(slug=slug):
                targets = lights.plan(slug, all_lights=True)
                bulbs = {f"{b}/{name}/{ep}/set"
                         for key, members in lights.house.members(slug in lights.house.OUTSIDE).items()
                         if key.startswith("light.") for b, name, ep in members}
                expected = {topic: {k: v for k, v in data["scene_add"].items()
                                    if k not in ("group_id", "ID", "name")}
                            for topic, data in compiled["proposed_device_entries"].items()
                            if topic in bulbs}
                self.assertEqual({t.topic: t.payload for t in targets}, expected)

    def test_scopes_and_omissions(self):
        for room, count in [("family_room", 13), ("bedroom", 8), ("vanity", 6),
                            ("office", 5), ("guest_room", 2), ("kitchen", 11)]:
            self.assertEqual(len(lights.plan("normal_evening", room=room)), count)
        self.assertEqual(len(lights.plan("at_sunset", room="outside")), 13)
        self.assertEqual(len(lights.plan("low_key", lights=["light.family_room_floor_lamp"])), 2)
        self.assertEqual(len(lights.plan("low_key", lights=["Family Room Floor Lamp 1"])), 1)
        for args in ({}, {"room": "bedroom", "all_lights": True}, {"room": "outside"},
                     {"lights": ["Pink Lamp", "Typo"]}, {"lights": ["Christmas Tree"]}):
            with self.assertRaises(ValueError):
                lights.plan("low_key", **args)
        with self.assertRaises(ValueError):
            lights.plan("kitchen_cleanup", room="family_room")

    def test_reads_each_save_and_instant_does_not_edit_yaml(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(lights, "SCENES", Path(tmp)):
            path = Path(tmp) / "low_key.yaml"
            for level in (44, 66):
                data = ('# ID\n# Fade seconds: 20\nentities:\n  light.pink_lamp: '
                        f'{{state: "on", brightness: {level}}}\n')
                path.write_text(data)
                for instant in (True, False):
                    target, = lights.plan("low_key", room="family_room", instant=instant)
                    self.assertEqual(target.payload, dict(state="ON", brightness=level,
                                                          transition=0 if instant else 20))
                    self.assertEqual(path.read_text(), data)

    @patch("builtins.print")
    @patch("zigbee2mqtt.scene_transport.connection")
    def test_publication_only_on_live_after_inventory_checks(self, connection, _):
        argv = ["preview_lights", "low_key", "--light", "Pink Lamp"]
        with patch("sys.argv", argv):
            lights.main()
        connection.assert_not_called()
        ha = connection.return_value.__enter__.return_value
        device = dict(friendly_name="Pink Lamp", model_id="LCA003",
                      endpoints={"11": {"clusters": {"input": ["genLevelCtrl", "genOnOff"]}}})
        ha.retained.side_effect = [{"state": "online"}, [device]] * 3
        with patch("sys.argv", argv + ["--check"]):
            lights.main()
        with patch("sys.argv", argv + ["--light", "Yellow Lamp", "--live"]):
            with self.assertRaisesRegex(RuntimeError, "Yellow Lamp"):
                lights.main()
        ha.call.assert_not_called()
        with patch("sys.argv", argv + ["--live"]):
            lights.main()
        ha.call.assert_called_once()
        self.assertEqual(ha.call.call_args.args, ("call_service",))
        kwargs = ha.call.call_args.kwargs
        self.assertEqual((kwargs["domain"], kwargs["service"]), ("mqtt", "publish"))
        data = kwargs["service_data"]
        self.assertEqual(data["topic"], "z2m-west/Pink Lamp/11/set")
        self.assertIs(data["retain"], False)
        self.assertEqual(set(json.loads(data["payload"])), {"state", "brightness", "color", "transition"})

    def test_stops_on_partial_failure(self):
        ha = Mock()
        ha.call.side_effect = [None, TimeoutError()]
        with self.assertRaisesRegex(RuntimeError, "1 publishes accepted"):
            lights.send(ha, lights.plan("low_key", room="family_room"))
        self.assertEqual(ha.call.call_count, 2)
