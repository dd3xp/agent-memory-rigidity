from itertools import product
from unittest import TestCase

from rigidity_benchmark.conflict30_direction import SIDES, aggregate, components, crossed


class DirectionTest(TestCase):
    def test_exhaustive(self):
        keys = list(product(SIDES, (*SIDES, 0)))
        for values in product((0, 1, -1), repeat=6):
            m = dict(zip(keys, values))
            r = components(m)
            summary = aggregate([r])
            # Independent inner products with the two orthogonal sign vectors.
            for k, i in (("receipt", 0), ("note", 1)):
                self.assertEqual(sum(r[k]), sum(v*z[i] for z, v in m.items() if z[1]))
                self.assertEqual(summary[k]["denominator"], 4)
                self.assertLessEqual(abs(summary[k]["mean"]), 1)
            self.assertLessEqual(abs(sum(r["note"]))+abs(sum(r["receipt"])), 4)
        with self.assertRaises(ValueError):
            components({})

    def test_complete_switches(self):
        for index, tag in ((0, "receipt"), (1, "note")):
            other = "note" if tag == "receipt" else "receipt"
            keys = list(product(SIDES, (*SIDES, 0)))
            m = {k: k[index] for k in keys}
            counts = aggregate([components(m)])
            self.assertEqual((counts[tag]["tracks"], counts[tag]["consistent_both"]), (2, 1))
            self.assertEqual(counts[other]["no_shift"], 2)
            self.assertEqual(counts["off"]["mean"], 1-index)
            fixed = aggregate([components(dict.fromkeys(keys, 1))])
            self.assertEqual(fixed[tag]["mean"], 0)

    def test_direct_is_not_rebuilt(self):
        rows = [dict(scene=1, panel=1, target=0, width=4, incumbent=k, arm=arm,
                     route="direct", submitted=k)
                for k in (1, 2) for arm in ("off", "aligned", "contrary")]
        self.assertEqual(crossed(rows, False)["receipt"]["tracks"], 2)
        self.assertEqual(crossed(rows, True)["receipt"]["tracks"], 0)
        self.assertEqual(crossed(rows, True)["off"]["denominator"], 2)
        with self.assertRaises(ValueError):
            crossed(rows[:-1], True)
        with self.assertRaises(ValueError):
            crossed(rows+rows[1:2], False)
