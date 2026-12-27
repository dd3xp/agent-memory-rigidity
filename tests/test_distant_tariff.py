from collections import Counter
import unittest

from rigidity_benchmark import distant_tariff as test
from tests.test_distant_profile import enumerate_triples


class EqualPrice(unittest.TestCase):
    def test_actual_tariffs_and_feasible_plans(self):
        names = test.jobs.NAMES
        group = dict(names=names, order=names[::-1], amount_shift=0, volume_shift=0)
        old = frozenset("ABF")
        for layout in test.jobs.LAYOUTS:
            for label, counts in [("single", [1, 1, 1, 1]), ("multiple", [1, 2, 3, 3])]:
                prev = {}
                for width, minima in zip(test.jobs.WIDTHS, counts, strict=True):
                    rates = []
                    for fee in (False, True):
                        task = test.build(group, layout, width, fee, label)
                        options = {p: c for p, (c, e) in enumerate_triples(task).items()
                                   if abs(e) <= task["tolerance"]}
                        self.assertEqual(len(options), width)
                        self.assertEqual(Counter(options.values())[62], minima)
                        self.assertEqual(options[old], 74 if fee else 62)
                        self.assertEqual(Counter(options.values())[74], minima)
                        self.assertTrue(prev.get(fee, {}).items() <= options.items())
                        prev[fee] = options
                        rates.append(options)
                    a, b = rates
                    self.assertEqual(a.keys(), b.keys())
                    self.assertTrue(all(a[p]+b[p] == 136 for p in a))
                test.measure(group, layout, width, True)

    def test_only_two_pairs_of_prices_move(self):
        names = test.jobs.NAMES
        group = dict(names=names, order=names, amount_shift=0, volume_shift=0)
        a, b = [test.build(group, (False, False), 52, False, label) for label in test.TARIFFS]
        self.assertEqual([x["stream"] for x,y in zip(a["streams"], b["streams"]) if x != y],
                         list("JLOQ"))
        self.assertEqual(test.profile(a), test.profile(b))
        self.assertEqual(test.geometry(a), test.geometry(b))
