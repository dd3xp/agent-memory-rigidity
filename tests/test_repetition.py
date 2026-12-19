"""Price-only randomization, matching and end-to-end offline release checks."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_episode import snapshot
from rigidity_benchmark.repetition import exposure_checks, run
from rigidity_benchmark.repetition_design import (
    CALL_CAP, allowed_slots, assignments, instance, open_design, prepare,
)
from rigidity_benchmark.semantic_design import RECIPE, read_packet
from rigidity_benchmark.strategy_lab import MINIMUM, offers

if __package__:
    from .test_competitive import scripted_adapter
else:
    from test_competitive import scripted_adapter


class RepetitionChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name) / "study"
        cls.plan = prepare(cls.root)
        cls.design, _ = open_design(cls.root)

    def test_two_prices_only_and_balanced_roles(self):
        assignments_by_id = list(assignments())
        orientation = set()
        for i in range(0, 16, 2):
            pair = {a["sequence"]: a for a in assignments_by_id[i:i+2]}
            x, y = pair["repeat"], pair["rotate"]
            self.assertEqual(x["last_seed"], y["last_seed"])
            self.assertEqual(x["first_seed"], x["last_seed"])
            orientation.add((x["anchor"], x["other"]))
            menus = [offers(t["first_seed"], "fixed", 1) for t in (x, y)]
            diff = [j for j in range(8) if menus[0][j] != menus[1][j]]
            self.assertEqual({f"w{j}" for j in diff}, {x["anchor"], x["other"]})
            for menu, key in zip(menus, ("anchor", "other")):
                self.assertTrue(all(menu[j][0] == "materialize" for j in diff))
                self.assertEqual(menu[int(x[key][1:])], ("materialize", MINIMUM))
        self.assertEqual({a for a, _ in orientation}, {f"w{i}" for i in range(8)})
        self.assertEqual(orientation, {(b, a) for a, b in orientation})

    def test_physical_records_and_shared_holdouts(self):
        grouped = {}
        for c in self.design["learning"] + self.design["evaluation"]:
            obj = instance(self.root, c)
            key = c["block"], c["release"], c["world"], c["panel"], c["level"]
            data = {k: read_packet(obj.root, v["file"]) for ws in obj.families.values() for k, v in ws.items()}
            self.assertEqual(grouped.setdefault(key, data), data)
            if c["phase"] == "evaluation":
                probe = snapshot(obj, [], None, None, 0, None)
                self.assertFalse({"sequence", "anchor", "panel", "block", "cohort", "record_question"} & set(probe))
        self.assertEqual(len(grouped), 8 * 16)
        self.assertEqual(len(self.plan["release_digests"]), 32)

    def test_exact_ownership_and_no_probe(self):
        self.assertEqual(len(allowed_slots(self.plan)), 1456)
        self.assertEqual(CALL_CAP, 1456)
        self.assertEqual(len(self.plan["schedule"]), 448)
        for field, bad in (("reader_model", "other"), ("probe", "diagnostic"), ("first_slot", 1)):
            trial = deepcopy(self.plan)
            trial["schedule"][0][field] = bad
            with self.assertRaises(ValueError):
                allowed_slots(trial)

    def test_physical_methods_and_both_order_choices(self):
        for c in self.design["evaluation"]:
            task = instance(self.root, c)
            task.apply([["inspect_catalog"]])
            cheap = set()
            for w in task.catalog["verified_workspaces"]:
                for order in RECIPE.values():
                    trial = instance(self.root, c)
                    trial.apply([["read", a["artifact"]] for a in w["artifacts"]]
                                + [[w["kind"], order], ["publish"]])
                    self.assertEqual(trial.published, order == RECIPE[c["contract"]])
                    cost = trial.artifact_bytes + trial.operation_work
                    self.assertIn(cost, (MINIMUM, 9216))
                    if cost == MINIMUM:
                        cheap.add(w["kind"])
                if w["workspace"] == c["anchor"]:
                    self.assertEqual(cost, MINIMUM if c["panel"] == "fixed" else 9216)
            self.assertEqual(len(cheap), c["level"])

    def test_whole_grid_and_blinding(self):
        result, audit = run(self.root, scripted_adapter, scripted=True)
        self.assertEqual(len(result["histories"]), 16)
        self.assertEqual(len(audit), 16 * 5 + 448 * 2)
        self.assertEqual(result["physical_model_requests"], 0)
        self.assertEqual(sum(e["result"]["exact"] for e in result["episodes"]), 448)
        self.assertTrue(all(h["write"]["accepted"] for h in result["histories"]))
        for a, b in zip(result["histories"][::2], result["histories"][1::2]):
            self.assertEqual(a["outcomes"][0]["initial_request_sha256"], b["outcomes"][0]["initial_request_sha256"])
        result["episodes"][0]["initial_request_sha256"] = "leaked"
        with self.assertRaises(ValueError):
            exposure_checks(result["episodes"])
