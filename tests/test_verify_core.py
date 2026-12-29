"""Check the public reader path against totals, splits and independent arithmetic."""
from copy import deepcopy
from fractions import Fraction
from math import comb
from unittest import TestCase

from research.paper import verify_core as core


class CoreEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = core.calculate()
        cls.main = cls.report["v64"]
        cls.packet = core.history.read(core.MAIN / "main-aggregates.json")
        cls.windows = core.history.read(core.MAIN / "three-window-aggregates.json")

    def test_harm_is_a_paired_behavior(self):
        methods = self.main["repriced35"]
        pair = self.main["switches35"]
        facts, procedure = methods["facts"], methods["procedure"]
        self.assertEqual((facts["delivered"], procedure["delivered"]), (94, 96))
        self.assertEqual((facts["optimal"], procedure["optimal"]), (92, 78))
        self.assertEqual((facts["old"], procedure["old"]), (1, 18))
        self.assertEqual((pair["optimal_to_old"], pair["old_to_optimal"]), (17, 0))
        self.assertEqual((pair["affected"], pair["histories"]), (8, 32))
        for arm, delivered in (("awm_lm", 93), ("awm_rule", 92)):
            self.assertEqual((methods[arm]["old"], methods[arm]["delivered"]), (0, delivered))

    def test_two_screens_and_three_bills(self):
        fees = self.main["fees35"]
        self.assertEqual((fees["originally_low"], fees["delivered_after"]), (94, 94))
        self.assertEqual((fees["intersection"], fees["low_to_old"]), (92, 16))
        self.assertEqual((fees["facts_after"], fees["self_after"]), (2038, 2228))
        self.assertEqual(fees["gap_inside"], 16 * (34 - 22) - 2)
        self.assertEqual(fees["gap_joint"], fees["gap_inside"] + 12)
        self.assertEqual(fees["gap_all"], fees["gap_joint"] + 44 - 50)

    def test_graph_opportunities_are_separate_from_submissions(self):
        rows = self.main["widths35"]

        def values(key):
            return tuple(rows[str(width)][key] for width in (2, 8, 16))

        self.assertEqual(values("orders"), (32, 32, 32))
        self.assertEqual(values("reachable"), (0, 22, 32))
        self.assertEqual(values("optimal_to_old"), (5, 6, 6))
        self.assertEqual(values("screened_optimal_to_old"), (5, 5, 6))
        self.assertEqual(sum(values("screened")), self.main["fees35"]["intersection"])

    def test_missing_slots_are_not_rejections(self):
        panel = self.main["three_windows31"]
        self.assertEqual((panel["observed_all"], panel["unknown_all"]), (1022, 2))
        self.assertEqual(panel["missing_by_cell"],
                         {"procedure": {"2-changed": 1}, "awm_lm": {"16-stable": 1}})
        proc = panel["repriced"]["procedure"]
        self.assertEqual((proc["observed"], proc["old"], proc["old_bounds"]), (95, 0, [0, 1]))
        self.assertEqual(panel["repriced"]["awm_lm"]["old_bounds"], [0, 0])

    def test_new_histories_one_vote_each(self):
        new = self.report["v69"]
        self.assertEqual(new["repriced_low"], dict(early=27, near=35, after=34))
        self.assertEqual((new["better"], new["worse"], new["tied"]), (9, 1, 26))
        self.assertEqual(new["better"], new["old_to_low"] + new["rejected_to_low"])
        self.assertEqual(new["histories"], 36)
        tail = sum(comb(10, k) for k in (0, 1, 9, 10))
        self.assertEqual(Fraction(new["two_sided_p"]), Fraction(tail, 2**10))
        self.assertEqual((new["joint"], new["saving_joint"], new["saving_all"]), (35, 84, 98))
        self.assertEqual(new["omission_histories"], 18)
        self.assertEqual(new["omission_near_both_low"], dict(procedure=18, facts=18))

    def test_wrong_source_and_pooled_miscount_fail(self):
        with self.assertRaisesRegex(ValueError, "released v64"):
            core.main_study(dict(self.packet, synthetic=True), self.windows)
        assigned = self.packet["models"][core.FULL]["scientific"]["assigned"]
        bad = deepcopy(assigned["changed_multi"])
        bad["totals"]["facts"]["optimal"] -= 1
        with self.assertRaisesRegex(ValueError, "Width mismatch"):
            core.full_methods(bad, assigned["cells"])

    def test_missing_is_not_imputed(self):
        with self.assertRaises(ValueError):
            core.incomplete(dict(self.windows, unknown=0), self.main["assigned_multi"])
