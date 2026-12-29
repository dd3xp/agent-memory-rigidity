"""Replay quoted prices through the public feasible-set oracle."""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import spare_quote as q


def repriced(task, names, sheet):
    proposal = deepcopy(task)
    by_name = dict(zip(names, sheet, strict=True))
    for row in proposal["streams"]:
        row["prices"] = dict(zip(q.jobs.ORDERS, by_name[row["stream"]], strict=True))
    return q.jobs.feasible(proposal)


class TestSpareQuote(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stats = q.calculate()

    def test_saved_counts(self):
        snapshot = Path(q.__file__).with_name("spare-quote.json")
        self.assertEqual(json.loads(snapshot.read_bytes()), json.loads(json.dumps(self.stats)))

    def test_independent_column_census(self):
        # Draw by stream from the remaining inventories; prune on the endpoint budgets.
        stock = [Counter(col) for col in zip(*q.ORIGINAL)]
        allowed = set()

        def walk(prefix, old, best):
            i = len(prefix)
            if old < 7 - i or best < 7 - i:
                return
            if i == 7:
                if old == best == 0:
                    allowed.add(prefix)
                return
            for row in product(*stock):
                if stock[0][row[0]] and stock[1][row[1]]:
                    for col, value in enumerate(row):
                        stock[col][value] -= 1
                    walk(prefix + (row,), old - row[int(q.jobs.A[i])],
                         best - row[int(q.jobs.B[i])])
                    for col, value in enumerate(row):
                        stock[col][value] += 1

        walk((), 34, 22)
        self.assertEqual(len(allowed), 405)
        self.assertEqual(allowed, set(q.column_permutations()))
        for sheet in q.SWAPS:
            self.assertIn(sheet, allowed)
            self.assertEqual(Counter(sheet), Counter(q.REFERENCE))
            for plan in (q.jobs.A, q.jobs.B):
                def prices(table):
                    return sorted(r[int(b)] for r, b in zip(table, plan, strict=True))
                self.assertEqual(prices(sheet), prices(q.REFERENCE))

    def test_fixed_prices_and_same_routes(self):
        groups = q.design.replica()["schedule"]
        self.assertEqual(len(groups), 32)
        for width, expected in [(2, (0, 0, 0)), (8, (13, 8, 0)), (16, (9, 9, 14))]:
            hits = Counter()
            for group in groups:
                names = group["names"]
                spec = q.jobs.task(group, item={"changed": True, "width": width})
                base = q.jobs.feasible(spec)
                a, b = [q.jobs.display(x, names) for x in (q.jobs.A, q.jobs.B)]

                def peaks(sheet):
                    costs = repriced(spec, names, sheet)
                    self.assertEqual(base.keys(), costs.keys())
                    self.assertEqual((costs[a], costs[b]), (34, 22))
                    self.assertEqual([x for x in costs if costs[x] <= 22], [b])
                    high = {x for x in costs if costs[x] > 34}
                    self.assertTrue(all(costs[x] == 35 for x in high))
                    ties = {x for x in costs if x != a and costs[x] == 34}
                    return high, ties

                self.assertEqual(peaks(q.REFERENCE), (set(), set()))
                left, right = [peaks(t) for t in q.SWAPS]
                for high, tied in (left, right):
                    self.assertLessEqual(len(high), 1)
                    self.assertFalse(tied)
                self.assertFalse(left[0] & right[0])
                together = left[0] | right[0]
                hits[bool(left[0]), bool(right[0])] += 1
                for price in range(4, 8):
                    one = list(q.ORIGINAL)
                    one[4] = (4, price)
                    above, equal = peaks(one)
                    self.assertEqual(above, together if price == 7 else set())
                    self.assertEqual(equal, together if price == 6 else set())
            self.assertEqual((hits[True, False], hits[False, True], hits[True, True]), expected)

    def test_upper_bounds(self):
        for w, bound, total in [("2", 0, 0), ("8", 13, 21), ("16", 23, 32)]:
            row = self.stats["widths"][w]
            self.assertEqual(row["matched"]["best_single"], bound)
            self.assertEqual(row["matched"]["union_all"], total)
            self.assertEqual(row["agreement"]["exact_partition_tasks"], 32)
            self.assertEqual(sum(row["matched"]["sheets_by_coverage"].values()), 405)
