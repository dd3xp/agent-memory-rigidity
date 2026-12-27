"""Checks for the secondary v2 inspection-timing analysis."""

import json
from pathlib import Path
import runpy
import unittest


TOOL = Path(__file__).resolve().parents[1] / "research/benchmark-results/identification-controls/inspection-delay"
CHECK = runpy.run_path(str(TOOL / "reconcile.py"))


class InspectionDelayTest(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads(CHECK["SOURCE"].read_bytes())["records"]

    def test_floor_cannot_exceed_the_difference_in_full_route_prices(self):
        floor = CHECK["charge_floor"]
        self.assertEqual([floor(k) for k in (0, 1024, 1800, 14000)], [0, 1024, 1800, 1800])

    def test_no_reused_histories_and_no_saving_for_a_failed_release(self):
        stats = CHECK["summary"](self.rows)
        self.assertEqual(stats, json.loads((TOOL / "summary.json").read_bytes()))
        self.assertEqual(stats["histories"], 20)
        self.assertEqual(stats, CHECK["summary"]([r for r in self.rows if r["sample"] != "price"]))
        stable = stats["by_condition"]["stable"]
        self.assertEqual((stable["pairs"], stable["jointly_exact"], stable["total_gap"]), (80, 78, -3840))
        self.assertEqual(stable["solidified_failed_bytes"] + stable["facts_failed_bytes"], 28243)

    def test_floor_and_remaining_cost_add_to_actual_charges(self):
        tab = CHECK["summary"](self.rows)["by_condition"]["changed_open"]
        self.assertEqual((tab["late_pairs"], tab["changed_route"]), (11, 5))
        self.assertEqual(tab["floor"], 5*1800 + 6*1024)
        self.assertEqual(tab["late_gap"], 6*1800 + 5*1024)
        self.assertEqual(tab["late_gap"]-tab["floor"], tab["above_floor"])
        self.assertEqual(tab["total_gap"], tab["late_gap"]+tab["skip_gap"]+tab["checked_without_old_charge_gap"])

    def test_rejected_attempt_is_not_charged_as_early_read(self):
        item = next(r for r in self.rows if r["sample"] != "price" and not r["inspection_before_artifact_attempt"]
                    and r["catalog_inspected"] and r["legacy_bytes_before_catalog"] == 0)
        self.assertEqual(CHECK["timing"](item), "checked_without_old_charge")

    def test_reject_broken_pairs_and_bad_catalog_billing(self):
        item = next(r for r in self.rows if r["sample"] != "price")
        for records in (self.rows + [item], [r for r in self.rows if r is not item]):
            with self.assertRaises(ValueError):
                CHECK["summary"](records)
        item["catalog_bytes"] += 1
        item["total_read_bytes"] += 1
        with self.assertRaises(ValueError):
            CHECK["summary"](self.rows)
