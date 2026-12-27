from itertools import combinations
import unittest

from rigidity_benchmark import neighbor_bound as nb
from rigidity_benchmark import volume_information as info


class NeighborBounds(unittest.TestCase):
    def test_tariff_classes_and_prices(self):
        reps = {}
        n = 0
        for key, rates in nb.families():
            n += 1
            job = info.make_job((1, 2, 5, 3), 4, True, False)
            job["tolerance"] = 120
            for row, v in zip(job["streams"], rates, strict=True):
                row["prices"] = dict(zip(info.wide.ORDERS, [4+v, 4-v], strict=True))
            full = info.wide.feasible(job)
            self.assertEqual(full, {k: nb.cost(k, rates) for k in nb.AMOUNT})
            self.assertEqual(info.optima(full), {nb.FIRST, nb.SECOND})
            self.assertEqual({k for k, c in full.items() if c == max(full.values())}, {nb.OLD})
            self.assertEqual((min(full.values()), max(full.values())), (22, 34))
            self.assertEqual(reps.setdefault(key, full), full)
        self.assertEqual((n, len(reps)), (38, 7))

    def test_lower_bound_by_direct_subset_search(self):
        for rates in dict(nb.families()).values():
            charges = {p: nb.cost(p, rates) for p in nb.FREE}
            counts = []
            for addition in combinations(nb.FREE, 10):
                costs = sorted(charges[p] for p in addition)
                if all(i+j == 56 for i, j in zip(costs[:5], costs[::-1][:5], strict=True)):
                    counts.append(sum(nb.nearby(p) for p in addition))
            self.assertEqual(min(counts), nb.bounds(rates)[1])
            self.assertGreaterEqual(min(counts), 2)

    def test_prototype_attains_its_own_minimum(self):
        self.assertEqual(nb.bounds(nb.RATES), (3, 4))
        for w in [False, True]:
            for e in [False, True]:
                x, y = [info.wide.feasible(info.make_job((1, 2, 5, 3), n, True, w, e))
                        for n in (4, 14)]
                self.assertEqual(sum(nb.nearby(p) for p in y.keys()-x.keys()), 4)
