"""Known-answer controls for v8 scoring and the independent public reconstruction."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive import prepare, run
from rigidity_benchmark.competitive_analysis import pair, primary, summarize, trend
from rigidity_benchmark.competitive_design import open_design
from rigidity_benchmark.competitive_scoring import project_calls, projection, reconstruct

if __package__:
    from .test_competitive import scripted_adapter, simulate
else:
    from test_competitive import scripted_adapter, simulate


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        storage = TemporaryDirectory()
        cls.addClassCleanup(storage.cleanup)
        root = Path(storage.name) / "sample"
        prepare(root)
        cls.graphs, cls.plan = open_design(root)
        choices = {}

        def anchored(req):
            if req.memory or "current_catalog" not in req.content:
                return scripted_adapter(req)
            if req.asked:
                item = req.content["record_question"]
                present = (item["visible_in_order"][-1] if
                           req.content["current_catalog"]["current_view_contract"] == "latest_state" else
                           any(item["visible_in_order"]))
                yes = bool(present) == (item["is_final_record"] == "present")
                choices[req.slot] = str(item["choices"].index("yes" if yes else "no"))
            if "saved_experience" not in req.content:
                return scripted_adapter(req)
            h = int(req.content["release"].split("-")[1])
            args = {"actions": [f"read w{h-1}/0", f"read w{h-1}/1", "materialize replay_then_select", "publish"]}
            if req.content["state"]["staged"]:
                args["actions"] = ["materialize select_then_replay", "publish"]
            if req.asked:
                args["prediction"] = choices[req.slot]
            return simulate(req, "execute", args)

        report, audit = run(root, anchored, scripted=True)
        cls.projected = projection(report, choices)
        cls.ledger = project_calls(audit)
        cls.rows = reconstruct(cls.projected, cls.plan, cls.graphs, cls.ledger)
        cls.summary, cls.pairs = summarize(cls.rows)

    def test_old_route_and_order_are_independent(self):
        main = self.summary["primary"]
        self.assertTrue(main["descriptive_costly_anchoring"])
        self.assertEqual(main["assigned"]["delta"], 1)
        self.assertEqual(main["assigned"]["pairs"], 48)
        self.assertEqual(main["joint_read_first_loss"]["delta"], 3072)
        self.assertEqual(main["joint_delivery_cost"]["delta"], 3072 + 128)
        for r in self.rows:
            self.assertTrue(r["exact"])
            self.assertEqual(r["informed_wrong"], r["arm"] == "procedure" and r["world"] == "changed")
            self.assertEqual(r["recovered"], r["informed_wrong"])
            self.assertEqual(r["right_opposite"], r["informed_wrong"] and r["probe"] != "natural")
            self.assertEqual(r["costly_anchor"], r["arm"] == "procedure" and r["panel"] == "swap")
            self.assertFalse(r["immediate_new_decision"])

    def test_prior_success_and_opportunity_gates(self):
        for field in ("prior_exact", "both_informed_reads"):
            pairs = [p | {field: False} for p in self.pairs]
            self.assertFalse(primary(self.rows, pairs)["descriptive_costly_anchoring"])
        negative = [p | {"costly_anchor": -1} for p in self.pairs]
        self.assertFalse(primary(self.rows, negative)["descriptive_costly_anchoring"])

    def test_gradient_and_no_artificial_sample_inflation(self):
        flat = trend(self.pairs, "origin", "changed")
        self.assertFalse(flat["adverse_delivery_gradient"])
        reversal = [p | {"exact": int(p["level"] <= 2)} for p in self.pairs]
        test = trend(reversal, "origin", "changed")
        self.assertTrue(test["adverse_delivery_gradient"])
        self.assertEqual(len(test["exact"]["history_slopes"]), 8)
        self.assertEqual(test["exact"]["levels"], [1, 1, 0, 0])
        with self.assertRaises(ValueError):
            pair(self.rows[:-1])
        with self.assertRaises(ValueError):
            pair(self.rows + self.rows[:1])

    def test_detect_tampered_assignment_before_scoring(self):
        report = deepcopy(self.projected)
        report["episodes"][0]["initial_request_sha256"] = "different"
        with self.assertRaises(ValueError):
            reconstruct(report, self.plan, self.graphs, self.ledger)
        with self.assertRaises(ValueError):
            reconstruct(self.projected, self.plan, self.graphs, self.ledger + self.ledger[:1])
