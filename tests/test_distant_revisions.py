from collections import Counter
from copy import deepcopy
from itertools import product
import unittest

from rigidity_benchmark import distant_jobs as jobs
from rigidity_benchmark import distant_revisions as rev


def brute(job):
    """Decide all 2^17 binary vectors without the three-row reduction."""
    rows = job["streams"]
    low = job["center"] - job["tolerance"]
    high = job["center"] + job["tolerance"]
    states = [(0, 0, 0, frozenset())]
    for row in rows:
        first, second = (row["prices"][choice] for choice in jobs.ORDERS)
        take = [(a+row["amount"], v+row["volume"], c+second, s | {row["stream"]})
                for a, v, c, s in states]
        states = [(a, v, c+first, s) for a, v, c, s in states]+take
    return {s: c for a, v, c, s in states if a == job["target"] and low <= v <= high}


def via_two(prices, origin, goal, radius):
    return sum(prices[origin] > prices[a] > prices[b] > prices[goal]
               and max(len(origin ^ a), len(a ^ b), len(b ^ goal)) <= radius
               for a, b in product(prices, repeat=2))


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = jobs.family("graph-only")
        cls.layout = jobs.LAYOUTS[0]
        cls.result = rev.inspect_group(cls.group, cls.layout)

    def test_exact_counts(self):
        rows = self.result["ladder"]
        self.assertEqual([r["feasible"] for r in rows], [4, 20, 36, 52])
        self.assertEqual([r["two_row_exchange"]["edges"] for r in rows], [2, 34, 82, 146])
        self.assertEqual([r["decreasing"]["4"]["from_old"][:3] for r in rows],
                         [[0, 1, 0], [0, 1, 20], [0, 1, 56], [0, 1, 108]])
        for r in rows:
            self.assertEqual(r["decreasing"]["2"]["from_old"], [0]*6)
            self.assertEqual(r["decreasing"]["6"]["from_old"][0], 1)
        self.assertEqual([r["decreasing"]["4"]["from_first_exchange"][2] for r in rows],
                         [0, 8, 24, 48])

    def test_28_matched_without_assuming_three_selected(self):
        stable = rev.matched_jobs(self.group, self.layout, False)
        changed = rev.matched_jobs(self.group, self.layout, True)
        for a, b, r in zip(stable, changed, self.result["controls"], strict=True):
            before, now = brute(a), brute(b)
            self.assertEqual(jobs.options(a), before)
            self.assertEqual(jobs.options(b), now)
            old, best = min(before, key=before.get), min(now, key=now.get)
            for radius in (2, 4, 6):
                self.assertEqual(via_two(now, old, best, radius), r["decreasing"][str(radius)]["from_old"][2])
        x, y = self.result["controls"]
        self.assertEqual(x["costs"], y["costs"])
        self.assertEqual([r["decreasing"]["4"]["from_old"][2] for r in (x, y)], [42, 26])
        self.assertEqual(x["decreasing"]["6"], y["decreasing"]["6"])
        self.assertEqual(x["decreasing"]["6"]["from_old"][2], 229)
        self.assertEqual(self.result["matched"]["residual_histogram_total_variation_numerator"], 30)

    def test_exhaustive_fixed_pool(self):
        rows = rev.partition_counts()
        self.assertEqual(sum(x["partitions"] for x in rows), 252)
        self.assertEqual([x["partitions"] for x in rows if x["width"] == 28], [72, 8])
        self.assertEqual([w for w, n in Counter(x["width"] for x in rows).items() if n > 1], [28])

    def test_invalid_controls(self):
        pair = rev.matched_jobs(self.group, self.layout, True)
        first = pair[0]
        prices = jobs.options(first)
        old, new = max(prices, key=prices.get), min(prices, key=prices.get)
        for bad in (deepcopy(first), deepcopy(pair[1])):
            if bad != first:
                bad["streams"][0]["prices"][jobs.ORDERS[0]] += 1
            with self.assertRaises(ValueError):
                rev.validate_match([first, bad], old, new)
        with self.assertRaises(ValueError):
            rev.structure(first, first)

    def test_no_equal_cost_edges(self):
        a, b, c = map(frozenset, ("AB", "BC", "CD"))
        paths = rev.cheaper_paths({a: 5, b: 5, c: 1}, 2)
        self.assertFalse(paths[a])
        self.assertEqual(paths[b], {1: 1})

    def test_layouts_do_not_change_counts(self):
        original = deepcopy(self.group)
        for layout in jobs.LAYOUTS:
            self.assertEqual(self.result, rev.inspect_group(self.group, layout))
        self.assertEqual(original, self.group)
