"""Test every public projection on synthetic decisions exclusively."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.reminder_design import allowed_slots, plan
from rigidity_benchmark.reminder_figure import checked, code
from rigidity_benchmark.reminder_public import derive, details, project, restore, tabulate
from rigidity_benchmark.reminder_trial import execute
from rigidity_benchmark.runner import load, save
from tests.test_incumbent import native_fixture


class PublicReminder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        with TemporaryDirectory() as td:
            root = Path(td)
            wire = DurableNative(root, allowed_slots(cls.plan), {"google": "unused"}, {"google": "fixture"},
                                 sender=native_fixture())
            report, audit = execute(root/"suite", cls.plan, wire, workers=4)
            cls.data, cls.ledger = project(cls.plan, report, audit)

    def test_from_three_inputs(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            for name, blob in (("plan", self.plan), ("actions", self.data), ("model-decisions", self.ledger)):
                save(root/(name+".json"), blob)
            out = root/"analysis"
            self.assertEqual(derive(root, out)["paths"], 288)
            self.assertEqual(len(load(out/"learning.json")), 16)
            self.assertEqual(len(load(out/"repairs.json")["decisions"]), 288)
            self.assertEqual(load(out/"costs.json")["all"]["unknown"]["input_tokens"], 312)
            self.assertFalse(load(out/"balance.json")["passed"])
            enrolled, grid, stats, _ = checked(root)
            self.assertEqual(len(enrolled), 8)
            self.assertEqual(len(grid), 96)
            self.assertEqual(stats["no_contribution"], 64)
            self.assertEqual(load(out/"strata.json")["both_repairs"],
                             {"facts": 32, "record": 32, "note": 32})

    def test_direct_and_other_asymmetry(self):
        data = deepcopy(self.data)
        allowed = allowed_slots(self.plan)
        for d in data["decisions"]:
            meta = allowed[d["slot"]]
            if meta["goal"] != "neither" and meta["arm"] == "note":
                d["commands"] = ["publish"]
            if meta["goal"] == "west" and meta["arm"] == "facts":
                d["commands"] = ["reset"]
        rows, scores, _ = restore(self.plan, data, self.ledger)
        self.assertEqual(scores["registered"]["net"], 64)
        self.assertEqual(scores["registered"]["two_sided_p"], 2/2**64)
        changes = [r for r in details(self.plan, rows) if r["goal"] != "neither"]
        agg = tabulate(changes)
        self.assertEqual(agg["comparisons"]["facts_to_note"]["net"], 32)
        self.assertEqual(agg["comparisons"]["facts_to_record"]["right_only"], 32)
        self.assertEqual(agg["comparisons"]["record_to_note"]["net"], 64)
        self.assertEqual(agg["arms"]["record"]["success_floor"], 64*12288)
        self.assertEqual(len(agg["patterns"]), 2)
        self.assertEqual({code(v["note"]) for v in scores["changed"]}, {"X"})
        self.assertEqual({code(v["facts"]) for v in scores["changed"]}, {"O", "R"})
        self.assertEqual({code(v["note"]) for v in scores["stable"]}, {"S"})

    def test_missing_member(self):
        data = deepcopy(self.data)
        del data["decisions"][1]
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)

    def test_seed_tampering(self):
        layout = deepcopy(self.plan)
        layout["acquisition"][0]["heldout"] += 100
        with self.assertRaises(ValueError):
            restore(layout, self.data, self.ledger)

    def test_extra_note_or_unlisted_operands(self):
        for key in ("workflow", "commands"):
            data = deepcopy(self.data)
            data["decisions"][0][key] = ["read unlisted-operand"]
            with self.assertRaises(ValueError):
                restore(self.plan, data, self.ledger)

    def test_fake_qualification(self):
        data = deepcopy(self.data)
        data["enrolled"][0]["deliveries"] = 1
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)

    def test_receipt_use_and_usage(self):
        ledger = deepcopy(self.ledger)
        ledger[1]["physical_attempts"] = ledger[0]["physical_attempts"]
        with self.assertRaises(ValueError):
            restore(self.plan, self.data, ledger)
        ledger = deepcopy(self.ledger)
        ledger[-1]["physical_attempts"][0]["usage"]["input_tokens"] = -1
        with self.assertRaises(ValueError):
            restore(self.plan, self.data, ledger)

    def test_mixed_group_or_arm(self):
        rows, _, _ = restore(self.plan, self.data, self.ledger)
        items = list(details(self.plan, rows[:6]))
        self.assertEqual([r["position"] for r in items], [1,2,3]*2)
        with self.assertRaises(ValueError):
            tabulate(items[1:])
        with self.assertRaises(ValueError):
            tabulate(items[:2]+items[:1])
