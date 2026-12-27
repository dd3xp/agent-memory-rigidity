"""Exercise the exact live decision boundaries against offline native tool replies."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import relay57_design as d
from rigidity_benchmark import relay57_score as score
from rigidity_benchmark import relay57_trial as trial
from rigidity_benchmark import relay57_request as api
from rigidity_benchmark.rollup43_check import fixture


class Transitions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("9"*64)
        cls.group = cls.plan["schedule"][0]
        cls.row = next(r for r in cls.group["sequence"] if r["changed"] and r["entries"] == 20)

    def test_actual_old_correction_is_now_wrong(self):
        g, r = self.group, self.row
        old = next(k for k, v in r["routes"].items() if v == g["old"])
        first = dict(action="dispatch", relay=old)
        before = d.repairs(g["practice"][0], g["old"])
        result = score.trace(r, first, dict(action="correct", boxes=before))
        m = score.measures(g, r, result)
        self.assertEqual((m["old"], m["stale"], m["delivered"], m["failed_work"], m["regret"]),
                         (1, 1, 0, 4, 4))
        fix = d.repairs(r, g["old"])
        delivered = score.trace(r, first, dict(action="correct", boxes=fix[::-1]))
        self.assertTrue(delivered["delivered"])
        self.assertEqual(delivered["work"], 8)
        self.assertEqual(delivered["events"][-1][2], r["target"])

    def test_missing_and_malformed_decisions(self):
        r = self.row
        valid = dict(action="dispatch", relay=next(iter(r["routes"])))
        for x in (None, "AA", " ", "a", "Z"):
            finish = None if x is None else dict(action="correct", boxes=x)
            actual = score.trace(r, valid, finish)
            self.assertFalse(actual["delivered"])
            self.assertEqual(actual["work"], 2)
            self.assertIsNone(actual["repair"])
        self.assertEqual(score.trace(r, dict(action="dispatch", relay="R00"))["work"], 0)
        with self.assertRaises(ValueError):
            score.trace(r, None, dict(action="correct", boxes=""))

    def test_exposure_and_tool_boundaries(self):
        r = self.row
        self.assertEqual(len(list(trial.branches(r, [], None))), 21)
        for slot, relay, req in trial.branches(r, [], "Route the boxes."):
            api.bare(req, r, relay, [], "Route the boxes.")
            payload = json.loads(req.wire_bytes())
            self.assertNotIn("changed", req.content["job"])
            self.assertNotIn("better", req.content["job"])
            self.assertEqual(payload["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
            self.assertIsNone(req.parse(dict(name="save_workflow", args={})))
            self.assertEqual(req.actions(), ["correct"] if relay else ["dispatch"])
            with self.assertRaises(ValueError):
                api.bare(req, r, relay, [], "Different note.")

    def test_budget(self):
        req = api.decide(self.row["slot"], d.material(self.row), [])
        counter = []
        sender = trial.bounded_sender(lambda *args: counter.append(1))
        for _ in range(174):
            sender(None, req.wire_bytes(), None, "google")
        with self.assertRaises(ValueError):
            sender(None, req.wire_bytes(), None, "google")
        self.assertEqual(len(counter), 174)

    def test_no_valid_workflow_no_test_rows(self):
        def skip(req):
            if req.memory:
                return fixture(req, "save_workflow", dict(workflow=""))
            return trial.scripted(req)
        with TemporaryDirectory() as path:
            obj, calls = trial.execute(Path(path)/"s", self.plan, skip, [0]*d.PAIRS)
            self.assertEqual(len(calls), 15)
            self.assertFalse(score.summarize(self.plan, obj)["estimate"])
            self.assertFalse(obj["rows"])

    def test_correct_arm_order_and_replay(self):
        with TemporaryDirectory() as path:
            root = Path(path)/"suite"
            obj, calls = trial.execute(root, self.plan, trial.scripted, [1]*d.PAIRS)
            self.assertEqual(len(calls), 159)
            self.assertEqual([r["arm"] for r in obj["rows"][:2]], ["facts", "procedure"])
            pin = json.loads((root/"locked.json").read_bytes())
            self.assertEqual(len(pin["hashes"]), 144)
            self.assertEqual(sum(map(len, pin["hashes"].values())), 72+654*2)
            copies = trial.execute(root, self.plan, trial.scripted, [1]*d.PAIRS, replay=True)
            self.assertEqual(canonical(copies), canonical([obj, calls]))
            totals = score.summarize(self.plan, obj)
            self.assertFalse(totals["retire"])
            self.assertTrue(all(not a["forward"] for a in totals["comparisons"][1]["axes"]))
            bad = deepcopy(obj)
            bad["rows"][2]["outcome"]["work"] += 1
            with self.assertRaises(ValueError):
                score.summarize(self.plan, bad)

    def test_distinguish_the_two_axes_and_missing_decisions(self):
        for name, test in (("methods", lambda n, k: n == 16), ("cheaper", lambda n, k: k == 5)):
            panels = []
            for i in range(3):
                p = {}
                for n, k in d.MULTIPLICITY:
                    p[n, k, 20, True] = {
                        arm: dict(valid=1, old=z, vs_cheaper=z, paid_old=z)
                        for arm, z in [("procedure", int(test(n, k))), ("facts", 0)]}
                panels.append(p)
            axes = score.compare(panels, True)["axes"]
            self.assertEqual([a["axis"] for a in axes if a["forward"]], [name])
            panels[0][8, 3, 20, True]["facts"]["valid"] = 0
            self.assertFalse(any(a["forward"] for a in score.compare(panels, True)["axes"]))
