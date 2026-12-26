"""Compare reduced counts to the checked source and another exact enumeration."""

import json
import unittest
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path

from research.paper import feedback_counts as fc
from research.paper import review_files

SUMMARY = (Path(__file__).resolve().parents[1] / "research" / "benchmark-results"
           / "release-v10-repair" / "analysis" / "summary.json")


def reduce_checked(summary):
    """Derive only the pooled weights. History nets can conceal opposing pairs."""
    main = summary["primary"]
    strata = Counter()
    groups = main["by_history"]
    if sum(abs(g["net"]) for g in groups) != main["randomization"]["nonzero_pairs"]:
        raise ValueError("The marginals cannot identify discordant weights")
    for g in groups:
        d = g["net"]
        if d:
            strata[g["pairs"], d > 0] += abs(d)
    bins = tuple((k, strata[k, True], strata[k, False]) for k in range(1, 5)
                 if strata[k, True] + strata[k, False])
    assigned = summary["worlds"]["changed"]["assigned"]
    return assigned, sum(g["pairs"] for g in groups), len(groups), bins


class FeedbackCountTests(unittest.TestCase):
    def test_reduced_input_matches_frozen_source(self):
        data = review_files.pinned("feedback", SUMMARY)
        full = review_files.feedback(data)
        summary = json.loads(data)
        self.assertEqual(reduce_checked(summary), fc.CHANGED)
        for name, frozen in (("changed", fc.CHANGED), ("stable", fc.STABLE)):
            world = summary["worlds"][name]
            self.assertEqual((world["assigned"], world["eligible"]), frozen[:2])
        result = fc.calculate(*fc.CHANGED)
        self.assertEqual((full.units, full.positions, full.net, full.estimate, full.tail),
                         (fc.CHANGED[1], fc.CHANGED[1], result.net, result.by_history,
                          str(Fraction(result.extreme, result.assignments))))
        self.assertEqual(result, (1, Fraction(1, 32), Fraction(1, 28), 2, 2))
        self.assertIsNone(fc.calculate(*fc.STABLE))

    def test_do_not_infer_missing_signs_from_cancelling_nets(self):
        ex = {"primary": {"by_history": [{"net": 0, "pairs": 2}],
                          "randomization": {"nonzero_pairs": 2}}}
        with self.assertRaisesRegex(ValueError, "cannot identify"):
            reduce_checked(ex)

    def test_distinct_weights_against_explicit_flips(self):
        # Four histories. Three eligible pairs carry zero contrast.
        sizes = (1, 2, 2, 3, 4, 4, 4)
        for signs in product((-1, 1), repeat=len(sizes)):
            bins = tuple((k, sum(d == 1 and j == k for j, d in zip(sizes, signs)),
                          sum(d == -1 and j == k for j, d in zip(sizes, signs)))
                         for k in range(1, 5))
            observed = sum(Fraction(d, k) for k, d in zip(sizes, signs)) / 4
            result = fc.calculate(64, 10, 4, bins)
            self.assertEqual(result.by_history, observed)
            self.assertEqual(result.by_pair, Fraction(sum(signs), 10))
            self.assertEqual(result.assignments, 2 ** len(sizes))
            self.assertEqual(result.extreme, sum(
                abs(sum(Fraction(d, k) for k, d in zip(sizes, trial))) >= abs(4 * observed)
                for trial in product((-1, 1), repeat=len(sizes))))

    def test_all_ties_have_an_estimate_unlike_no_eligible_pairs(self):
        self.assertEqual(fc.calculate(64, 5, 2, ()), (0, 0, 0, 1, 1))
        self.assertIsNone(fc.calculate(64, 0, 0, ()))

    def test_infeasible_populations(self):
        for counts in ((64, 1, 0, ()), (64, 18, 17, ()), (64, 0, 0, ((1, 1, 0),)),
                       (64, 3, 2, ((2, 1, 0), (2, 0, 1))), (64, 4, 1, ((2, 1, 1),)),
                       (64, 4, 2, ((1, 1, 0), (2, 1, 0))), (64, 4, 1, ((4, 5, 0),)),
                       (64, 4, 2, ((2, 1, -1),)), (64, 3, 1, ((3, True, 0),)),
                       (64, 3, 1, ((3, 0, 0),)), (64, 3, 1, ((5, 0, 1),))):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                fc.calculate(*counts)
