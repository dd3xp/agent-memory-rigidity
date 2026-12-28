"""Compare analytical intervals with every hidden row pairing on tiny tables."""

from itertools import combinations_with_replacement, permutations
from unittest import TestCase

from rigidity_benchmark.rollup_cue_cost_bounds import FACES, support


def counts(row):
    return dict(lower=row.count(-1), same=row.count(0), higher=row.count(1))


class AdjacentBounds(TestCase):
    def test_all_four_history_margins(self):
        margins = list(combinations_with_replacement((-1, 0, 1, None), 4))
        for a in margins:
            for b in margins:
                totals = {}
                for order in set(permutations(b)):
                    joint = [y-x for x, y in zip(a, order) if x is not None and y is not None]
                    totals.setdefault(len(joint), []).append(sum(joint))
                expected = {n: (min(v), max(v)) if n else None for n, v in totals.items()}
                self.assertEqual(support(counts(a), counts(b), 4), expected)

    def test_empty_intersection_is_not_a_zero_bill(self):
        a = counts([0, 0])
        self.assertEqual(support(a, a, 4), {0: None, 1: (0, 0), 2: (0, 0)})
        self.assertEqual(support(a, counts([]), 4), {0: None})

    def test_reversal_counts_both_costs(self):
        a, b = counts([-1]*32), counts([1]*32)
        self.assertEqual(support(a, b), {32: (64, 64)})
        self.assertEqual(support(b, a), {32: (-64, -64)})

    def test_one_unmatched_delivery_can_explain_a_gap(self):
        a, b = counts([1, 0, 0]), counts([0, 0])
        self.assertEqual(support(a, b, 3), {2: (-1, 0)})

    def test_cue_changes_only_one_pointer(self):
        flags = {"neither_costly": (0, 0), "letter_costly": (1, 0),
                 "row_costly": (0, 1), "both_costly": (1, 1)}
        self.assertEqual(len({(x, y) for _, _, x, y in FACES}), 4)
        for cue, held, x, y in FACES:
            i = {"字母": 0, "行号": 1}[cue]
            self.assertEqual((flags[x][i], flags[y][i]), (0, 1))
            self.assertEqual(flags[x][1-i], flags[y][1-i])
            self.assertEqual(flags[x][1-i], int("高价" in held))

    def test_malformed_counts(self):
        for missing in (-1, True, 33):
            with self.assertRaises(ValueError):
                support(counts([]), dict(counts([]), lower=missing))
        with self.assertRaises(ValueError):
            support(counts([]), counts([1]*16+[0]*17))
