from collections import Counter
from itertools import combinations, product
import unittest

from rigidity_benchmark import crossed48_score as registered
from rigidity_benchmark import crossed48_support as check


def split(m):
    # Enumerate the six equally likely assignment sets without using the scorer.
    return [sum(1 if i in left else -1 for i in range(m)) for left in combinations(range(4), 2)]


class ConditionalLaw(unittest.TestCase):
    def test_all_single_pairs_against_direct_reassignment(self):
        for row in product(range(3), repeat=4):
            a, b, c, d = row
            count = Counter(x*y for x in split(a+c) for y in split(b+d))
            result = check.independent_check([row])
            self.assertEqual(result["max_statistic"], max(count))
            self.assertEqual(result["denominator"], 36)
            self.assertEqual(result["numerator"], sum(v for k, v in count.items() if k >= (a-c)*(b-d)))
            self.assertIsNone(result["critical_statistic"])

    def test_two_pair_exhaustion(self):
        cells = list(product(range(3), repeat=4))
        for rows in product(cells, repeat=2):
            got = check.independent_check(rows)
            expected = registered.exact([registered.contrasts(r) for r in rows])
            self.assertEqual({k: got[k] for k in expected}, expected)

    def test_all_possible_class_counts(self):
        for a in range(21):
            for b in range(21-a):
                for c in range(21-a-b):
                    p = check.polynomial(a, b, c)
                    radius = a+2*b+4*c
                    self.assertEqual(len(p), 2*radius+1)
                    self.assertEqual(p[-1], 1)
                    self.assertEqual(sum(p), 2**a * 6**b * 18**c)
                    cutoff = check.critical(a, b, c)
                    self.assertEqual(cutoff is not None, sum(p) >= 20)
                    if cutoff is not None:
                        self.assertGreater(p[cutoff+radius], 0)
                        self.assertLessEqual(20*sum(p[cutoff+radius:]), sum(p))
                        lower = max(i for i, w in enumerate(p[:cutoff+radius]) if w)
                        self.assertGreater(20*sum(p[lower:]), sum(p))

    def test_collapsed_support_and_boundaries(self):
        self.assertIsNone(check.independent_check([]))
        self.assertEqual(check.independent_check([(2, 2, 2, 2)]*20)["p"], 1)
        self.assertFalse(check.independent_check([(1, 1, 0, 0)]*4)["signal"])
        self.assertTrue(check.independent_check([(1, 1, 0, 0)]*5)["signal"])
        for case in ([(1, 1, 0)], [(1, 1, 3, 0)], [(2, 2, 0, 0)]*21):
            with self.assertRaises(ValueError):
                check.independent_check(case)

    def test_crossover_identity(self):
        for row in product(range(3), repeat=4):
            a, b, c, d = row
            summary = registered.contrasts(row)
            interaction = ((a-b-c+d)**2-summary["disagreements"])/16
            self.assertEqual(4*(summary["note_squared"]-interaction), check.project(row)[1])


class ScenarioLaw(unittest.TestCase):
    def test_atomic_kernel_with_eight_actual_coins(self):
        brute = Counter()
        for outcomes in product((0, 1), repeat=8):
            hits = [a+b for a, b in zip(outcomes[::2], outcomes[1::2], strict=True)]
            brute[check.project(hits)] += 5**8
        self.assertEqual(brute, check.kernel([5]*4))

    def test_null_detects_at_most_five_percent(self):
        for p in ((3, 3, 3, 3), (5, 1, 5, 1), (0, 10, 0, 10)):
            for cell in check.sensitivity(p, p, sizes=(1, 2, 3)):
                self.assertLessEqual(20*cell["detected"], cell["denominator"])

    def test_shared_effect_invisible_and_unequal_delivery(self):
        for p in ([0]*4, [10]*4, [0, 10, 0, 10]):
            s, = check.sensitivity(p, p, sizes=(10,))
            self.assertEqual(s["attainable"], 0)
        # A 50% old rate conditional on delivery, with 100% vs 20% delivery.
        gated = tuple(5*r//10 for r in (10, 10, 2, 2))
        self.assertEqual(check.kernel(gated), check.kernel([5, 5, 1, 1]))

    def test_pooled_tail_ignores_direction_across_widths(self):
        selective = (5, 5, 1, 1)
        null = (3, 3, 3, 3)
        self.assertEqual(check.sensitivity(selective, null, (1, 3)),
                         check.sensitivity(null, selective, (1, 3)))

    def test_extreme_note_and_crossover(self):
        for p, detection in [((10, 10, 0, 0), 1), ((10, 0, 0, 10), 0)]:
            cell, = check.sensitivity(p, p, sizes=(1,))
            self.assertEqual(cell["attainable_rate"], 1)
            self.assertEqual(cell["detection_rate"], detection)

    def test_one_block_matches_frozen_brute_force(self):
        laws = []
        for p in [(5, 5, 1, 1), (3, 3, 3, 3)]:
            weights = []
            for row in product(range(3), repeat=4):
                w = 1
                for k, rate in zip(row, p, strict=True):
                    w *= ((10-rate)**2, 2*rate*(10-rate), rate**2)[k]
                weights.append((registered.contrasts(row), w))
            laws.append(weights)
        weight = sum(x*y for (r, x), (s, y) in product(*laws) if registered.exact([r, s])["signal"])
        expected, = check.sensitivity([5, 5, 1, 1], [3]*4, sizes=(1,))
        self.assertEqual(weight, expected["detected"])
