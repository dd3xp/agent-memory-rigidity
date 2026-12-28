"""The fee label reference is auxiliary to the registered scoring functions."""

from collections import Counter
from copy import deepcopy
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import awm64_fee as fee
from rigidity_benchmark import awm64_trial as trial
from rigidity_benchmark import fee64_sensitivity as aux
from rigidity_benchmark.awm64_score import fee_score
from tests.test_awm64 import sample


HARM = (1, 1, 4, False)
TIE = (0, 0, 0, True)
REVERSE = (-1, 0, -4, False)


class FeeReferenceTest(TestCase):
    def test_brute_force_including_reversals_and_tied_labels(self):
        blocks = [(HARM, TIE, TIE), (REVERSE, TIE, HARM), ((1, 1, -3, False), TIE, TIE)]
        counts = Counter()
        for assignment in product(*(permutations(b) for b in blocks)):
            cols = list(zip(*assignment))
            d = tuple(sum(x[0] for x in col) for col in cols)
            n = tuple(sum(x[1] for x in col) for col in cols)
            b0 = sum(x[2] for x in cols[0])
            loc = sum(a[0] > 0 and a[2] > 0 and b[3] and c[3] for a, b, c in assignment)
            counts[d+n+(b0, loc)] += 1
        self.assertEqual(counts, aux._distribution(blocks))
        self.assertEqual(sum(counts.values()), 216)

    def test_no_support_for_a_change(self):
        r = aux.reference([(TIE, TIE, TIE)] * 8, 8)
        self.assertEqual(r["assignments"], 6**8)
        self.assertEqual(r["screen_assignments"], 0)
        for counts in r["reference_counts"].values():
            self.assertEqual(counts, dict(support=1, tied=6**8, at_least=6**8))

    def test_identical_outcomes_at_registered_prices(self):
        r = aux.counterexample()
        self.assertTrue(r["synthetic"] and r["distinct_at_one_eighth"])
        exact = r["illustrative_label_reference"]
        self.assertTrue(exact["screen"])
        self.assertEqual(exact["localized"], 8)
        self.assertEqual(exact["omit_one_ranges"]["D0-D2"], [7, 7])
        self.assertEqual(exact["reference_counts"]["twice_zero_vs_paid"]["at_least"], 2**8)
        self.assertEqual(exact["reference_counts"]["second_difference"]["at_least"], 4**8)
        self.assertEqual(aux.reference([(HARM, TIE, TIE)] * 8, 5)["screen_assignments"], 0)

    def test_real_scorer_contract_and_missing_delivery(self):
        groups = design.build("1"*64)["fee"]
        with TemporaryDirectory() as temp:
            report = trial.lane_run(Path(temp), "fee", groups, sample)
        before = deepcopy(report)
        out = aux.sensitivity(groups, report)
        self.assertEqual(report, before)
        self.assertTrue(out.pop("available"))
        self.assertEqual(out, aux.counterexample()["illustrative_label_reference"])
        self.assertEqual(out["screen"], fee_score(groups, report)["descriptive_screen"])
        first = groups[0]["sequence"][0]
        row = next(r for r in report["rows"] if r["slot"] == first["visits"][0])
        row["result"] = fee.trace(first, row["result"]["service"])
        self.assertEqual(aux.sensitivity(groups, report),
                         {"available": False, "reason": "incomplete delivery"})
