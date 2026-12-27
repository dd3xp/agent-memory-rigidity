"""Forward probability flow and direct reachable sets check the backward recursions."""
from collections import defaultdict
from fractions import Fraction
import unittest

from rigidity_benchmark import distant_recovery as study
from rigidity_benchmark.distant_jobs import NAMES, WIDTHS, heldout
from tests.test_distant_profile import enumerate_triples


GROUP = dict(names=NAMES, order=NAMES, amount_shift=0, volume_shift=0)
LAYOUT = (False, False)
OLD = frozenset("ABF")


def forward(prices, first, radius):
    def successors(plan):
        moves = {p for p, v in prices.items() if v < prices[plan] and len(p-plan) <= radius//2}
        return moves or {plan}

    floor = min(prices.values())
    mass = {first: Fraction(1)}
    branches = [{q} for q in successors(first)]
    greedy = {first}
    for i in range(6):
        if i:
            branches = [{r for p in branch for r in successors(p)} for branch in branches]
        adv = defaultdict(Fraction)
        for p, value in mass.items():
            choices = successors(p)
            for q in choices:
                adv[q] += value/len(choices)
        mass = adv
        greedy = {q for p in greedy for q in successors(p)
                  if prices[q] == min(prices[k] for k in successors(p))}
        lows = [min(prices[p] for p in branch) for branch in branches]
        yield mass, lows, all(prices[p] == floor for p in greedy)


class Recovery(unittest.TestCase):
    def test_forward_flow_and_reachable_sets(self):
        cases = [heldout(GROUP, LAYOUT, w, True, False) for w in WIDTHS]
        for pair in (study.errors.variants, study.revisions.matched_jobs):
            cases.extend(pair(GROUP, LAYOUT, True))
        for case in cases:
            d = {p: cost for p, (cost, e) in enumerate_triples(case).items()
                 if abs(e) <= case["tolerance"]}
            for radius in (2, 4, 6):
                result = study.recovery(d, OLD, radius)
                for row, (prob, best, greedy) in zip(result["horizons"], forward(d, OLD, radius), strict=True):
                    self.assertEqual(sum(prob.values()), 1)
                    self.assertEqual(row["best_excess"], min(best)-62)
                    self.assertEqual(row["greedy_guaranteed"], greedy)
                    self.assertEqual(row["first_uniform_then_best"], dict(
                        optimal=str(Fraction(best.count(62), len(best))),
                        mean_excess=str(Fraction(sum(best), len(best))-62)))
                    self.assertEqual(row["every_edit_uniform"], dict(
                        optimal=str(sum(v for p, v in prob.items() if d[p] == 62)),
                        mean_excess=str(sum(v*(d[p]-62) for p, v in prob.items()))))
                    self.assertEqual(row["first_moves_by_best_excess"],
                                     {str(v-62): best.count(v) for v in set(best)})

    def test_early_and_late_rankings(self):
        def odds(item, h, policy):
            return Fraction(item["horizons"][h-1][policy]["optimal"])

        data = study.per_layout(GROUP, LAYOUT)
        series = data["ladder"]
        for h, targets in [(2, ["1/2", "1/6", "1/10", "1/14"]),
                           (3, ["1/2", "5/6", "9/10", "13/14"])]:
            self.assertEqual([odds(x, h, "first_uniform_then_best") for x in series],
                             list(map(Fraction, targets)))
        for pair in (data["fixed_row_values"], data["matched_signed_errors"]):
            a, b = pair
            self.assertGreater(a["three_edits_exact_paths"], b["three_edits_exact_paths"])
            self.assertLess(odds(a, 3, "every_edit_uniform"), odds(b, 3, "every_edit_uniform"))
            for h in range(1, 7):
                self.assertEqual(a["horizons"][h-1]["first_uniform_then_best"],
                                 b["horizons"][h-1]["first_uniform_then_best"])

    def test_cheapest_move_ties_and_stopping(self):
        a, b, c, end = map(frozenset, ("ABC", "ABD", "ABE", "ADF"))
        prices = {a: 74, b: 66, c: 66, end: 62}
        row = study.recovery(prices, a, 2)["horizons"][-1]
        self.assertFalse(row["greedy_guaranteed"])
        self.assertEqual(row["every_edit_uniform"], dict(optimal="1/2", mean_excess="2"))
        at_end = study.recovery(prices, end, 2)
        self.assertEqual(at_end["first_choices"], 0)
        for item in at_end["horizons"]:
            self.assertTrue(item["greedy_guaranteed"])
            self.assertEqual(item["every_edit_uniform"], dict(optimal="1", mean_excess="0"))
        with self.assertRaises(ValueError):
            study.recovery(prices, a, 3)
