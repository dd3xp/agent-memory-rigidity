"""Synthetic set identities and regression checks on the two public v64 panels."""

from itertools import product
import json
from pathlib import Path
import unittest

from research.paper import both_prices as bp


class IntersectionChecks(unittest.TestCase):
    def test_union_equality_is_necessary_for_the_disjoint_shortcut(self):
        # Every possible collection of four failure sets on three synthetic jobs.
        for masks in product(range(8), repeat=4):
            sizes = [v.bit_count() for v in masks]
            union = masks[0] | masks[1] | masks[2] | masks[3]
            disjoint = all(sum(v >> bit & 1 for v in masks) <= 1 for bit in range(3))
            if disjoint:
                bp.disjoint_check(3, 3 - union.bit_count(), sizes)
            else:
                with self.assertRaises(ValueError):
                    bp.disjoint_check(3, 3 - union.bit_count(), sizes)

    def test_shared_old_is_a_tie_above_the_minimum(self):
        f = bp.Outcomes(30, 1, 0, 1, 0)
        m = bp.Outcomes(26, 6, 0, 0, 0)
        contrast = dict(higher=5, lower=0, joint=31, to_old=5)
        self.assertEqual(bp.shared_changed(f, m, contrast), 25)

    def test_unidentified_ties_are_refused(self):
        arm = bp.Outcomes(30, 0, 1, 1, 0)
        with self.assertRaises(ValueError):
            bp.shared_changed(arm, arm, dict(higher=0, lower=0, joint=30, to_old=0))

    def test_unknown_and_rejection_survive_separately(self):
        row = dict(n=31, optimal=30, old=0, delivered=30, absent=0)
        self.assertEqual(bp.outcomes(row, "changed"), bp.Outcomes(30, 0, 0, 1, 1))
        with self.assertRaises(ValueError):
            bp.outcomes(row, "stable")

    def test_pairwise_range_cannot_overfill_a_panel(self):
        with self.assertRaises(ValueError):
            bp.paired(32, 31, 30, 31, 29)


class ReleasedChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = bp.calculate()

    def test_public_snapshot(self):
        path = Path(bp.__file__).with_name("both-prices.json")
        self.assertEqual(self.results, json.loads(path.read_bytes()))

    def test_single_price_ranking_does_not_determine_both_prices(self):
        rows = self.results["gemini35"]["arms"]
        f, lm = rows["facts"], rows["awm_lm"]
        self.assertEqual(lm["changed"]["low"] - f["changed"]["low"], 1)
        self.assertEqual((lm["both_confirmed"], f["both_confirmed"]), ([90, 90], [91, 91]))
        self.assertEqual(rows["awm_rule"]["both_confirmed"], [88, 88])
        self.assertEqual(rows["procedure"]["both_confirmed"], [77, 78])
        self.assertEqual(rows["procedure"]["incomplete"], 0)

    def test_screening_removes_discordant_answers(self):
        rows = self.results["gemini35"]["arms"]
        for arm, common, low, outside in (("awm_lm", 92, 89, 2), ("awm_rule", 91, 87, 4)):
            pair = rows[arm]["versus_facts"]
            screen = pair["screened"]
            self.assertEqual((screen["eligible"], screen["memory_low"], screen["facts_low"]),
                             (common, low, low))
            self.assertEqual(pair["excluded"]["facts_only_confirmed"], outside)
            self.assertEqual(pair["excluded"]["extra_confirmed"], [1, 1])

    def test_two_gaps_do_not_cross_arms_or_widths(self):
        panel = self.results["gemini31"]
        for arm, lo, hi in (("facts", 92, 92), ("procedure", 93, 94),
                            ("awm_lm", 92, 93), ("awm_rule", 94, 94)):
            row = panel["arms"][arm]
            self.assertEqual(row["both_confirmed"], [lo, lo])
            self.assertEqual(row["both_possible"], [lo, hi])
        gaps = {(w, arm, price) for w, v in panel["widths"].items() for arm, r in v["arms"].items()
                for price in ("stable", "changed") if r[price]["unknown"]}
        self.assertEqual(gaps, {("2", "procedure", "changed"), ("16", "awm_lm", "stable")})

    def test_every_dual_facts_deficit_has_confirmed_memory_success_in_31(self):
        panel = self.results["gemini31"]
        for arm in bp.METHODS:
            for w, v in panel["widths"].items():
                missed = v["assigned"] - v["arms"]["facts"]["both_confirmed"][0]
                observed = v["arms"][arm]["versus_facts"]["both"]
                self.assertEqual(observed["extra_confirmed"], [missed, missed], (arm, w))
        self.assertEqual(panel["arms"]["awm_rule"]["versus_facts"]["both"]["shared_low"], 90)

    def test_mutated_screen_cannot_support_the_rescue_deduction(self):
        source = bp.SOURCE
        full = json.loads((source / "main-aggregates.json").read_bytes())
        partial = json.loads((source / "three-window-aggregates.json").read_bytes())
        _, cells = bp.read_cells(full["models"]["gemini-3.5-flash-lite"], partial)
        transitions = {a: partial["methods"][a]["transitions"] for a in bp.METHODS}
        screen = partial["joint"]["shared_stable_facts_adjusted"]
        with self.assertRaises(ValueError):
            bp.check_rescues(cells, transitions, screen + 1, 4)
        transitions["awm_lm"]["miss"] = 0
        with self.assertRaises(ValueError):
            bp.check_rescues(cells, transitions, screen, 4)


if __name__ == "__main__":
    unittest.main()
