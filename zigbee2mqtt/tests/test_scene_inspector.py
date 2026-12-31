"""No network access required. Use synthetic endpoint responses and compiler targets."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from zigbee2mqtt import inspect_scenes as inspector
from zigbee2mqtt.scene_color import conversion
from zigbee2mqtt.scene_report import render


class InspectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = inspector.plans()

    def setUp(self):
        self.view = dict(groupid=40, sceneid=12, status=0, transtime=15,
                         extensionfieldsets=[
                             dict(clstId=6, extField=[1]),
                             dict(clstId=8, extField=[253]),
                             dict(clstId=768, extField=[20672, 21555])])
        self.table = dict(groupid=40, capacity=40, scenelist=[12], scenecount=1,
                          views=[self.view])
        self.row = dict(id="test", name="Pink Lamp", endpoint=11, groups=[40], errors=[],
                        tables=[dict(groupid=0, capacity=40, scenelist=[], scenecount=0, views=[]),
                                self.table])
        self.bridge = dict(rows=[self.row], groups={"40": "house_scenes"}, errors=[], labels={})
        scope = dict(bridges=["z2m-west"], device="Pink Lamp", endpoint=11, scene=None)
        self.snapshot = dict(scope=scope, captured="2026-12-31T05:35:54Z", errors=[],
                             bridges={"z2m-west": self.bridge}, actions={})
        self.catalog = {"good_morning": deepcopy(self.catalog["good_morning"])}

    def result(self):
        return inspector.compare(self.snapshot, self.catalog)

    def test_expected_scene_and_empty_slots(self):
        self.assertTrue(self.result()["ok"])
        self.assertEqual(self.result()["counts"], {"match": 1})
        self.catalog["good_morning"]["entries"].clear()
        self.assertEqual(self.result()["counts"], {"stale": 1})
        self.table.update(scenelist=[], scenecount=0, views=[])
        self.assertEqual(self.result()["omitted"], 1)
        self.assertTrue(self.result()["ok"])

    def test_missing_and_unreadable_are_not_successes(self):
        self.table.update(views=[])
        self.assertEqual(self.result()["counts"], {"unreadable": 1})
        self.table.update(scenelist=[], scenecount=0)
        self.assertEqual(self.result()["counts"], {"missing": 1})
        self.row["tables"].clear()
        self.assertFalse(self.result()["ok"])
        self.bridge["rows"].clear()
        self.assertFalse(self.result()["ok"])

    def test_wrong_group_and_script_drift(self):
        self.row["groups"] = []
        self.assertFalse(self.result()["ok"])
        self.row["groups"] = [40]
        self.snapshot["scope"].update(device=None, scene="good_morning")
        with patch.object(inspector, "expected", return_value={("Pink Lamp", 11): {40: [12]}}):
            self.assertFalse(self.result()["ok"])
            self.snapshot["actions"]["good_morning"] = self.catalog["good_morning"]["action"]
            self.assertTrue(self.result()["ok"])
            self.catalog["good_morning"]["file_action"] = {}
            self.assertFalse(self.result()["ok"])

    def test_wrong_fade_power_level_color_and_view(self):
        self.view.update(transtime=2)
        for field in self.view["extensionfieldsets"]:
            field["extField"][0] = 0
        result = self.result()
        self.assertFalse(result["ok"])
        self.assertEqual(len(result["rows"][0]["problems"]), 4)
        self.view["groupid"] = 1
        self.assertEqual(self.result()["counts"], {"unreadable": 1})

    def test_local_scene_and_report_escaping(self):
        self.row["groups"].append(1)
        self.row["tables"].append(dict(groupid=1, capacity=40, scenelist=[1], scenecount=1,
                                       views=[dict(self.view, sceneid=1, groupid=1)]))
        malicious = "</script><script>alert(1)</script>"
        self.bridge["labels"]["1/1"] = malicious
        result = self.result()
        self.assertTrue(result["ok"])
        self.assertEqual(result["counts"], {"unmanaged": 1, "match": 1})
        html = render(dict(self.snapshot, comparison=result))
        self.assertNotIn(malicious, html)
        self.assertNotIn("__SNAPSHOT__", html)
        self.assertIn("Pink Lamp", html)

    def test_color_conversions_stay_narrow(self):
        goal = {"color": {"x": .1358, "y": .0445}}
        actual = {"color": {"x": .167, "y": .04}}
        self.assertTrue(conversion(goal, actual, "LCT007"))
        self.assertIsNone(conversion(goal, actual, "LCA005"))
        self.assertIsNone(conversion(goal, actual, "other"))
        self.assertIsNone(conversion(goal, {"color": {"x": .17, "y": .04}}, "LCT007"))
        white = {"color": {"x": .31269, "y": .32288}}
        self.assertTrue(conversion({"color_temp": 153}, white, "LST002"))
        self.assertIsNone(conversion({"color_temp": 370}, white, "LST002"))
        self.assertIsNone(conversion({"color_temp": 153}, dict(white, color_temp=500), "LST002"))
        self.assertTrue(inspector.differences({"transition": 15}, {"transition": 2}, True))

    def test_cannot_pass_when_bridge_has_lost_the_member(self):
        d = dict(friendly_name="Pink Lamp", ieee_address="test",
                 endpoints={"11": {"clusters": {"input": ["genScenes"]}}})
        group = dict(id=40, friendly_name="house_scenes", members=[])
        jobs, _, _, errors = inspector.inventory("z2m-west", [d], [group], self.catalog, "Pink Lamp", 11)
        self.assertEqual(len(jobs), 1)
        self.assertIn("missing from bridge group", errors[0])

    def test_offline_cli_nonzero_on_mismatch(self):
        self.view["transtime"] = 2
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "readback.json"
            inspector.output(path, json.dumps(dict(self.snapshot, version=1)))
            with patch("sys.argv", ["inspector", "--from-json", str(path)]), \
                 patch.object(inspector, "plans", return_value=self.catalog), patch("builtins.print"):
                self.assertEqual(inspector.main(), 1)

    def test_post_deploy_archives_success_and_failure_without_losing_history(self):
        self.snapshot.update(version=1, actions={"good_morning": self.catalog["good_morning"]["action"]})
        self.snapshot["scope"].update(device=None, endpoint=None)
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, XDG_STATE_HOME=tmp), \
             patch("sys.argv", ["inspector", "--post-deploy"]), patch("builtins.print"), \
             patch.object(inspector, "plans", return_value=self.catalog), \
             patch.object(inspector, "expected", return_value={("Pink Lamp", 11): {40: [12]}}), \
             patch.object(inspector, "capture", return_value=self.snapshot) as capture:
            latest = Path(tmp) / "ha-config/scene-reports/latest"
            self.assertEqual(inspector.main(), 0)
            capture.assert_called_once_with(self.catalog, dict(
                bridges=list(inspector.BRIDGES), device=None, scene=None, endpoint=None))
            first = latest.resolve()
            self.assertIn("Pink Lamp", (first / "index.html").read_text())
            self.view["transtime"] = 3
            self.assertEqual(inspector.main(), 1)
            self.assertNotEqual(first, latest.resolve())
            for folder, passed in [(first, True), (latest, False)]:
                self.assertEqual(json.loads((folder / "readback.json").read_text())["comparison"]["ok"], passed)
                for filename in ("index.html", "readback.json"):
                    self.assertEqual((folder / filename).stat().st_mode & 0o077, 0)
            self.assertIn("transition expected 15", (latest / "index.html").read_text())
            second = latest.resolve()
            with patch.object(inspector, "render", side_effect=OSError), self.assertRaises(OSError):
                inspector.main()
            self.assertEqual(latest.resolve(), second)

    def test_connection_failure_is_reportable(self):
        scope = dict(bridges=["z2m-west"], device=None, scene=None, endpoint=None)
        with patch("zigbee2mqtt.scene_transport.connection", side_effect=OSError("offline")):
            snapshot = inspector.capture(self.catalog, scope)
        snapshot["comparison"] = inspector.compare(snapshot, self.catalog)
        self.assertFalse(snapshot["comparison"]["ok"])
        self.assertIn("HA script connection failed: offline", render(snapshot))


class TransportTest(unittest.TestCase):
    def test_wrong_endpoint_aborts_and_cleans_up_only_its_own_extension(self):
        from zigbee2mqtt.scene_transport import scan
        from unittest.mock import Mock
        ha = Mock()
        ha.next.return_value = dict(id="other", name="Pink Lamp", endpoint=11)
        target = dict(id="expected", name="Pink Lamp", endpoint=11, groups={40: [12]}, dump=False)
        with self.assertRaisesRegex(RuntimeError, "Mismatched"), patch("sys.stderr"):
            list(scan(ha, "z2m-west", [target]))
        save, remove = ha.extension.call_args_list
        self.assertEqual(remove.args, save.args[:2])
        self.assertTrue(save.args[1].startswith("scene-inspector-"))
        self.assertNotIn("scene_add", save.args[2])
        self.assertNotIn("recall", save.args[2])
