"""No live provider. Vary commands to isolate the effect of the submitted product."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.availability_design import allowed_slots, bounded_sender, plan
from rigidity_benchmark.availability_public import derive, details, project, restore, stratify, width_rates
from rigidity_benchmark.availability_trial import execute
from rigidity_benchmark.runner import load, save
from tests.test_incumbent import native_fixture


class PublicAvailability(unittest.TestCase):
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
            widths = load(out/"widths.json")
            self.assertEqual(widths["missing"], [])
            self.assertEqual(widths["rates"]["facts_keep"]["rebuilt_success"]["zero"], 8)
            stats = load(out/"strata.json")
            self.assertEqual(stats["blocks"]["facts_expired"]["all_optimal"], 24)
            self.assertEqual(stats["strata"]["stable"]["catalog_work_per_arm"], 768*24)
            self.assertEqual(stats["strata"]["stable"]["arms"]["note_keep"]["success_excess"], 12288*24)
            self.assertEqual(stats["strata"]["changed"]["arms"]["note_keep"]["success_floor"], 48*12288)

    def test_direct_both_directions(self):
        for arm, sign in (("note_keep", 1), ("note_expired", -1)):
            data = deepcopy(self.data)
            for d in data["decisions"]:
                if self.allowed[d["slot"]]["arm"] == arm:
                    d["commands"] = ["publish"]
            rows, scores, _ = restore(self.plan, data, self.ledger)
            self.assertEqual(scores["registered"]["net"], sign*48)
            self.assertEqual(scores["registered"]["two_sided_p"], 2/2**48)
            self.assertEqual(scores["registered"]["supports_improvement"], sign > 0)
            s = stratify(list(details(self.plan, rows)), scores)
            self.assertEqual(s["owners"]["1"]["omitting"], sign*42)
            self.assertEqual(s["strata"]["changed"]["arms"][arm]["delivered_fixed_path_flipped"], 0)
            self.assertEqual(s["strata"]["stable"]["arms"][arm]["delivered_fixed_path_flipped"], 24*(sign < 0))
            self.assertEqual(s["strata"]["changed"]["difference_in_nets"], sign*48)

    def test_effect_without_extra_failures(self):
        data = deepcopy(self.data)
        for d in data["decisions"]:
            m = self.allowed[d["slot"]]
            if m["goal"] != "neither" and m["arm"].startswith("note"):
                if m["arm"] == "note_keep":
                    d["commands"] = ["publish"]
                else:
                    old = self.plan["acquisition"][m["block"]-1]["lesson"]["orders"]
                    d["commands"][-2] = " ".join([d["commands"][-2].split()[0], *old])
        rows, scores, _ = restore(self.plan, data, self.ledger)
        self.assertEqual(scores["registered"]["no_contribution"], 48)
        tab = stratify(list(details(self.plan, rows)), scores)
        change = tab["strata"]["changed"]["comparisons"]["note_keep_to_note_expired"]
        self.assertEqual(change["neither"], 48)
        self.assertEqual(change["routes"], [dict(left="direct_rejected", right="rebuilt_old", n=48)])

    def test_equal_weight_histories(self):
        rows, _, _ = restore(self.plan, self.data, self.ledger)
        entries = list(details(self.plan, rows))
        for r in entries:
            if r["history"] == 1 and r["width"] > 2 and r["goal"] == "east":
                r["route"] = "rebuilt_old"
        widths = width_rates(entries)
        self.assertEqual(widths["rates"]["note_expired"]["rebuilt_old"]["mean"], 1/16)
        self.assertEqual(width_rates([])["rates"]["note_keep"]["rebuilt_old"]["mean"], None)
        with self.assertRaises(ValueError):
            width_rates([r for r in entries if r["width"] != 2])

    def test_no_eligible_people(self):
        data = deepcopy(self.data)
        data["decisions"] = []
        for h in data["enrolled"]:
            h.update(note=False, staged=False)
        ledger = [e for e in self.ledger if "arm" not in self.allowed[e["slot"]]]
        rows, stats, _ = restore(self.plan, data, ledger)
        self.assertEqual(rows, [])
        self.assertIsNone(stats["registered"]["two_sided_p"])
        self.assertEqual(stratify([], stats)["strata"]["stable"]["states"], 0)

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
