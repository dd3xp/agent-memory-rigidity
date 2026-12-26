"""Check the finite planning grid with the frozen trial scorer and a separate recurrence."""

from collections import Counter
from contextlib import redirect_stdout
from fractions import Fraction
from functools import lru_cache
import io
from itertools import product
from math import comb
import unittest

from research.paper import choice_resolution as resolution
from research.paper import replication_decision as review
from rigidity_benchmark.rollup43_score import exact


@lru_cache(None)
def original(up, down, n):
    scores = exact([1]*up + [-1]*down + [0]*(n-up-down))
    return scores["net"] > 0 and 20*scores["extreme"] <= scores["support"]


def distribution_check(net, reverse, group):
    """Add one draw at a time and merge equal count states. Use the original public scorer."""
    table = {(0, 0): 1}
    draws_per_history = 3 // group
    for i in range(1, 24*draws_per_history + 1):
        more = Counter()
        for (a, b), total in table.items():
            more[a + group, b] += total*(net + reverse)
            more[a, b + group] += total*reverse
            more[a, b] += total*(6-net-2*reverse)
        table = {k: v for k, v in more.items() if v}
        if i % draws_per_history == 0:
            assert sum(table.values()) == 6**i
            hits = sum(count for (a, b), count in table.items() if original(a, b, group*i))
            yield Fraction(hits, 6**i)


class PlanningChecks(unittest.TestCase):
    def test_decision_matches_original_including_ties(self):
        for h in range(1, 7):
            for a in range(3*h+1):
                for b in range(3*h+1-a):
                    self.assertEqual(resolution.favorable(a, b), original(a, b, 3*h))

    def test_oriented_test(self):
        self.assertFalse(resolution.favorable(5, 0))
        self.assertTrue(resolution.favorable(6, 0))
        self.assertFalse(resolution.favorable(0, 6))
        self.assertFalse(resolution.favorable(0, 0))

    def test_equal_net(self):
        self.assertEqual(resolution.equal_net(6), (True, False))
        for trace, expected in (([1]*6 + [0]*12, Fraction(1, 32)),
                                ([1]*12 + [-1]*6, Fraction(7795, 32768))):
            x = exact(trace)
            self.assertEqual(x["net"], 6)
            self.assertEqual(Fraction(x["extreme"], x["support"]), expected)

    def test_alternatives_every_admission(self):
        for net, rev, count in product(range(4), (0, 1), (1, 3)):
            mode = {1: "independent_pairs", 3: "shared_sign"}[count]
            grid = list(distribution_check(net, rev, count))
            self.assertEqual(len(grid), 24)
            for h, expected in enumerate(grid, 1):
                self.assertEqual(resolution.chance(h, net, rev, mode), expected)
            first = next((h for h in range(2, 25, 2) if grid[h-1] >= Fraction(4, 5)), None)
            self.assertEqual(resolution.first_balanced(net, rev, mode), first)

    def test_one_direction_binomial(self):
        for mode, n, limit in (("independent_pairs", 18, 6), ("shared_sign", 6, 2)):
            closed = sum(comb(n, j)*2**(n-j) for j in range(limit, n+1))
            self.assertEqual(resolution.chance(6, 2, 0, mode), Fraction(closed, 3**n))

    def test_hypothetical_symmetric_effects_are_not_the_sharp_null(self):
        self.assertGreater(resolution.chance(6, 0, 1, "shared_sign"), Fraction(1, 20))
        for case in review.SCENARIOS:
            self.assertEqual(resolution.chance(6, 0, 0, case), 0)

    def test_no_missing_imputed(self):
        self.assertIsNone(resolution.chance(0, 2, 0, "shared_sign"))
        self.assertEqual(review.capacity(0, 27)["logical"], 18)
        self.assertEqual(review.capacity(0, 27)["primary_pairs"], 0)
        with self.assertRaises(ValueError):
            resolution.equal_net(0)

    def test_bad_inputs(self):
        for net, rev in ((3, 2), (4, -1), (2.0, 0), (7, 0), (False, 0)):
            with self.assertRaises(ValueError):
                resolution.sixths(net, rev)
        for count in (-1, True, 0.5):
            with self.assertRaises(ValueError):
                resolution.favorable(count, 0)
            with self.assertRaises(ValueError):
                resolution.chance(count, 2, 0, "shared_sign")
        with self.assertRaises(ValueError):
            resolution.chance(6, 2, 0, "ignored")

    def test_ceiling(self):
        self.assertEqual(review.capacity(6, 10)["margin"], 0)
        self.assertFalse(review.capacity(6, 11)["fits"])
        self.assertEqual(review.capacity(6, 27)["margin"], -17)
        self.assertEqual(review.capacity(5, 27)["margin"], 15)
        for h, extra in ((-1, 0), (7, 0), (6, -1)):
            with self.assertRaises(ValueError):
                review.capacity(h, extra)

    def test_frozen_arms(self):
        plan = review.read(review.release(45) / "plan.json")
        protocol = review.read(review.registration(45))
        review.audit_plan(plan, protocol)
        specimen = plan["schedule"][0]["sequence"][0]
        specimen["arm"] = "off" if specimen["arm"] == "note" else "note"
        with self.assertRaises(ValueError):
            review.audit_plan(plan, protocol)

    def test_material_scale(self):
        at_six = [r for r in review.tables()["alternatives.csv"] if r["net"] == Fraction(1, 3)]
        self.assertEqual([r["at_least_80"] for r in at_six], [0] * 4)
        self.assertEqual([r["first_even_through_24"] for r in at_six], [8, 8, 18, 24])

    def test_frozen_outputs(self):
        with redirect_stdout(io.StringIO()):
            review.check()
