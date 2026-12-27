"""Counterexamples for literal copying and independent costs for the synthetic graph."""

from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import advance62_design, advance62_trial, advance62_score
from rigidity_benchmark import timing61_design, timing61_trial, timing61_score
from rigidity_benchmark import practice_action as audit, practice_fees as fees
from tests.test_advance62_paths import make


def delivered(i=0, choose=None, inspect=False):
    j = i if choose is None else choose
    return dict(delivered=True, steps=[[f"stage:{i}"]*2, ["inspect" if inspect else "waive"]*2,
                                       [f"finish:{j}"]*2])


class RecordedActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = timing61_design.build("2e"*32)
        cls.b = advance62_design.build("d9"*32)
        with TemporaryDirectory() as tmp:
            cls.s, _ = timing61_trial.execute(Path(tmp)/"a", cls.a, timing61_trial.scripted, [1, 0]*16)
            cls.t, _ = advance62_trial.execute(Path(tmp)/"b", cls.b, advance62_trial.scripted, [0, 1]*20)

    def evaluate(self, report):
        stats = advance62_score.summarize(self.b, report)
        return audit.actions(self.b, report, "v62", stats)

    def test_check_first_is_not_a_waiver(self):
        episode = delivered(inspect=True)
        episode["steps"][:2] = episode["steps"][:2][::-1]
        self.assertEqual(audit.prior([episode, delivered(inspect=True)], delivered()), dict(
            same_path=False, any_waiver=False, same_prepayment=False, same_finish=True))

    def test_label_change_breaks_literal_prefix(self):
        self.assertEqual(audit.prior([delivered(), delivered()], delivered(7)), dict(
            same_path=False, any_waiver=True, same_prepayment=False, same_finish=False))

    def test_pieces_from_two_different_exercises_do_not_make_a_copy(self):
        first = delivered()
        first["steps"].pop()
        first["delivered"] = False
        result = audit.prior([first, delivered(inspect=True)], delivered())
        self.assertEqual(result, dict(same_path=False, any_waiver=True, same_prepayment=True, same_finish=True))

    def test_same_finish_different_prepayment(self):
        prior = delivered(7, choose=0)
        result = audit.prior([prior, prior], delivered())
        self.assertTrue(result["same_finish"])
        self.assertFalse(result["same_prepayment"])

    def test_both_assigned_graphs(self):
        stats = timing61_score.summarize(self.a, self.s)
        one = audit.actions(self.a, self.s, "v61", stats)
        two = self.evaluate(self.t)
        self.assertEqual(one["assigned"]["assigned-4"]["benefit"], 4)
        self.assertEqual(one["assigned"]["assigned-10"]["benefit"], -2)
        self.assertEqual(two["assigned"]["A4"]["costly_misses"], 8)
        self.assertEqual(two["assigned"]["C10"]["costly_misses"], 0)

    def test_reverse_and_missing_are_retained(self):
        partial = deepcopy(self.t)
        for r in partial["rows"]:
            if r["cell"] == "A4" and r["owner"] == 1:
                make(r, r["arm"] == "procedure", (0, 1 if r["arm"] == "procedure" else 0))
            if r["cell"] == "A4" and r["owner"] == 2 and r["arm"] == "facts":
                make(r)
        row = self.evaluate(partial)["assigned"]["A4"]
        self.assertEqual((row["reverse"], row["forward"], row["missing_action"], row["joint"]), (1, 6, 1, 7))
        self.assertEqual(row["costly_misses"], 6)

    def test_a_higher_waiver_bill_does_not_imply_review_was_worthwhile(self):
        altered = deepcopy(self.t)
        for r in altered["rows"]:
            if r["cell"] == "B10" and r["owner"] == 1:
                make(r, r["arm"] == "facts", (0, 1) if r["arm"] == "facts" else (1, 1))
        high = self.evaluate(altered)["assigned"]["B10"]
        self.assertEqual(high["forward_costlier"], 1)
        self.assertEqual(high["costly_misses"], 0)

    def test_no_excess_beyond_eligibility(self):
        tab = self.evaluate(self.t)
        tab["assigned"]["B10"]["prior"]["any_waiver"] = 1
        with self.assertRaises(ValueError):
            audit.verify_group("v62", tab, advance62_score.summarize(self.b, self.t))

    def test_immutable_release(self):
        changed = deepcopy(self.t)
        changed["rows"][0]["outcome"]["paid"][0] += 4
        with self.assertRaises(ValueError):
            audit.actions(self.b, changed, "v62", advance62_score.summarize(self.b, self.t))


class ActionControl(unittest.TestCase):
    def test_all_432_prices_from_direct_charges(self):
        total = 0
        for price, (review, bundle) in [
                (rate, policy) for rate in (46, 42) for policy in fees.PRACTICE.values()] + [
                (22, policy) for policy in fees.TEST.values()]:
            tariff = fees.Tariff(price, review, bundle)
            a = [34, 50, 38, 40, 42, 44, 46, 48]
            b = [34, price, *a[2:]]
            for mode, admin in (("review", review), ("bundle", bundle)):
                bills = Counter()
                for x, y in product(range(8), repeat=2):
                    if mode == "bundle" and x != y:
                        with self.assertRaises(ValueError):
                            tariff.invoice(mode, (x, y))
                        continue
                    actual = tariff.invoice(mode, (x, y))
                    expected = 2*admin + a[x] + b[y] + 4*((x != 0)+(y != 0))
                    self.assertEqual(actual, expected)
                    bills[expected] += 1
                    total += 1
                self.assertEqual(tariff.branches()[mode]["totals"], sorted([k, v] for k, v in bills.items()))
        self.assertEqual(total, 432)

    def test_reversal_retains_delivery_and_best_cost(self):
        data = fees.summary()
        for action, old in data["practice"].items():
            for episode in old:
                self.assertEqual(episode["best"], action)
                self.assertEqual(episode["branches"][action]["routes"], [0, 0])
                self.assertEqual(episode["branches"][action]["floor"], 70)
                self.assertEqual(episode["gap"], 4)
        for action in fees.LABELS:
            rates = [s["branches"][action] for s in data["test"].values()]
            self.assertEqual(rates[0]["routes"], rates[1]["routes"])
            self.assertEqual([r["floor"] for r in rates], [68, 76] if action == "review" else [72, 72])

    def test_generic_waiver_and_repetition_have_distinct_profiles(self):
        probes = fees.summary()["test"]
        generic = fees.signature(probes, "adapt", "skip")
        repeated = fees.signature(probes, "adapt", "repeat")
        for level in ("low", "high"):
            self.assertEqual(generic[level]["interaction"], 0)
            self.assertEqual(repeated[level]["interaction"], 1)
        self.assertEqual(repeated["low"]["excess"], [0, 4])
        self.assertEqual(repeated["high"]["excess"], [4, 0])

    def test_contrast_alone_does_not_identify_repetition(self):
        probes = fees.summary()["test"]
        for rule in ("adapt", "repeat"):
            data = fees.signature(probes, rule, rule)
            self.assertTrue(all(v["interaction"] == 0 for v in data.values()))
            self.assertEqual(sum(sum(v["procedure_loss"]) for v in data.values()), 0 if rule == "adapt" else 8)

    def test_no_silent_tie_resolution(self):
        with self.assertRaises(ValueError):
            fees.describe(fees.Tariff(46, 2, 2))


if __name__ == "__main__":
    unittest.main()
