from collections import Counter
from itertools import combinations, permutations, product
import unittest

from rigidity_benchmark import distant_profile as study
from rigidity_benchmark.distant_jobs import NAMES, ORDERS


def enumerate_triples(task):
    rows = task["streams"]
    low, high = min(r["amount"] for r in rows), max(r["amount"] for r in rows)
    assert 2*high < task["target"] < 4*low
    candidates = {}
    for triple in combinations(rows, 3):
        if sum(r["amount"] for r in triple) != task["target"]:
            continue
        names = frozenset(r["stream"] for r in triple)
        total = sum(r["prices"][ORDERS[int(r["stream"] in names)]] for r in rows)
        candidates[names] = (total, sum(r["volume"] for r in triple)-task["center"])
    return candidates


class Profile(unittest.TestCase):
    def test_same_pair_sums_with_different_individual_volumes(self):
        (a, b), (c, d) = study.tails()
        self.assertNotEqual(sorted(a+b), sorted(c+d))
        self.assertEqual(Counter(i+j for i, j in product(a, b)),
                         Counter(i+j for i, j in product(c, d)))

    def test_bad_translation(self):
        with self.assertRaises(ValueError):
            study.translate((0, 1, 2, 15, 16))

    def test_exhaustive_triples_and_intermediates(self):
        group = dict(names=NAMES, order=NAMES, amount_shift=0, volume_shift=0)
        expected = study.verify(group, (False, False))
        start, end = frozenset("ABF"), frozenset("CDG")
        for changed in (False, True):
            first, last = (start, end) if changed else (end, start)
            seen = []
            for task, stats in zip(study.variants(group, (False, False), changed), expected, strict=True):
                raw = enumerate_triples(task)
                self.assertEqual(len(raw), 145)
                actual = {s: c for s, (c, e) in raw.items() if abs(e) <= task["tolerance"]}
                self.assertEqual(len(actual), 28)
                seen.append(Counter((c, len(s ^ start), len(s ^ end), e) for s, (c, e) in raw.items()))
                for radius in (2, 4, 6):
                    paths = sum(actual[first] > actual[x] > actual[y] > actual[last] and
                                max(len(first ^ x), len(x ^ y), len(y ^ last)) <= radius
                                for x, y in permutations(actual, 2))
                    self.assertEqual(paths, stats["three_step"][str(radius)])
            self.assertEqual(*seen)
        self.assertEqual([s["exchange"]["sizes"] for s in expected], [[2, 2, 24], [2, 2, 10, 14]])
        self.assertEqual([s["three_step"]["4"] for s in expected], [41, 34])
        self.assertEqual([s["three_step"]["6"] for s in expected], [253, 253])
