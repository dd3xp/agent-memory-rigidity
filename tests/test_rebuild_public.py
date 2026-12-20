"""No live provider. Vary commands to isolate the effect of the submitted product."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.rebuild_design import allowed_slots, bounded_sender, plan
from rigidity_benchmark.rebuild_public import derive, details, project, restore, stratify, tabulate
from rigidity_benchmark.rebuild_trial import execute
from rigidity_benchmark.rebuild_figure import checked, code
from rigidity_benchmark.runner import load, save
from tests.test_incumbent import native_fixture


class PublicRebuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        cls.allowed = allowed_slots(cls.plan)
        with TemporaryDirectory() as td:
            root = Path(td)
            wire = DurableNative(root, cls.allowed, {"google": "unused"}, {"google": "fixture"},
                                 sender=bounded_sender(native_fixture()))
            report, audit = execute(root/"suite", cls.plan, wire, workers=4)
            cls.data, cls.ledger = project(cls.plan, report, audit)

    def test_three_inputs(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            for name, blob in (("plan", self.plan), ("actions", self.data), ("model-decisions", self.ledger)):
                save(root/(name+".json"), blob)
            out = root/"analysis"
            self.assertEqual(derive(root, out)["paths"], 288)
            self.assertEqual(len(load(out/"learning.json")), 16)
            self.assertEqual(load(out/"costs.json")["all"]["unknown"]["input_tokens"], 312)
            self.assertFalse(load(out/"balance.json")["passed"])
            enrolled, grid, result, _ = checked(root)
            self.assertEqual(len(grid), 96)
            self.assertEqual(len(enrolled), 8)
            self.assertEqual(result["no_contribution"], 64)
            self.assertEqual({code(x) for row in grid.values() for x in row.values()}, {"S"})
            stats = load(out/"strata.json")
            self.assertEqual(stats["blocks"]["facts"]["all_optimal"], 32)
            self.assertEqual(stats["strata"]["stable"]["prefix_work_per_arm"], 768*32)
            self.assertEqual(stats["strata"]["changed"]["arms"]["record"]["success_floor"], 64*12288)

    def replace_orders(self, arm):
        mutated = deepcopy(self.data)
        for d in mutated["decisions"]:
            meta = self.allowed[d["slot"]]
            if meta["arm"] == arm and meta["goal"] != "neither":
                old = self.plan["acquisition"][meta["block"]-1]["lesson"]["orders"]
                batch = d["commands"]
                batch.insert(-1, " ".join([batch[-2].split()[0], *old]))
        return mutated

    def test_both_directions(self):
        for arm, sign in (("note", 1), ("record", -1)):
            data = self.replace_orders(arm)
            rows, stats, _ = restore(self.plan, data, self.ledger)
            self.assertEqual(stats["registered"]["net"], 64*sign)
            self.assertEqual(stats["registered"]["two_sided_p"], 2/2**64)
            s = stratify(list(details(self.plan, rows)), stats)
            self.assertEqual(s["blocks"][arm]["old_product_all"], 32)
            self.assertEqual(s["owners"]["1"]["omitting"], 56*sign)
            group = s["strata"]["changed"]
            self.assertEqual(group["arms"][arm]["failed_work"], 64*12800)
            self.assertEqual(group["comparisons"]["record_to_note"]["net"], 64*sign)

    def test_erased_products(self):
        data = self.replace_orders("note")
        for d in data["decisions"]:
            if self.allowed[d["slot"]]["arm"] == "note":
                d["commands"].insert(-1, "reset")
        rows, scores, _ = restore(self.plan, data, self.ledger)
        self.assertEqual(scores["registered"]["no_contribution"], 64)
        s = tabulate(list(details(self.plan, rows)))
        self.assertEqual(s["arms"]["note"]["product"], {"no_product": 96})
        self.assertEqual(s["comparisons"]["record_to_note"]["left_only"], 96)

    def test_independent_missing_and_duplicate_checks(self):
        data = deepcopy(self.data)
        data["decisions"].pop(0)
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)
        ledger = deepcopy(self.ledger)
        ledger[3]["physical_attempts"] = ledger[0]["physical_attempts"]
        with self.assertRaises(ValueError):
            restore(self.plan, self.data, ledger)

    def test_reject_noncanonical_and_private_strings(self):
        data = deepcopy(self.data)
        data["decisions"][0]["commands"] = ["read unspecified", "publish"]
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)
        data["decisions"][0]["commands"] = ["read unavailable", "publish"]
        data["decisions"][0]["extra"] = "private"
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)

    def test_unrelated_roster(self):
        trial = deepcopy(self.plan)
        trial["acquisition"][0]["heldout"] += 1
        with self.assertRaises(ValueError):
            restore(trial, self.data, self.ledger)
