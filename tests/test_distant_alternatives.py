from collections import Counter
from itertools import product
import unittest

from rigidity_benchmark import distant_alternatives as d


def dynamic(job):
    """Branch on both choices of every row without reducing to triples."""
    states = Counter({(0, 0, 0): 1})
    for r in job["streams"]:
        out = Counter()
        for (a, v, p), n in states.items():
            for bit, price in enumerate(r["prices"]):
                if a+bit*r["amount"] <= job["target"]:
                    out[a+bit*r["amount"], v+bit*r["volume"], p+price] += n
        states = out
    result = Counter()
    for (a, v, p), n in states.items():
        if a == job["target"] and abs(v-job["center"]) <= job["tolerance"]:
            result[p] += n
    return result


class RemoteChoices(unittest.TestCase):
    def test_two_sided_anchor_control_and_histogram(self):
        for degree in (1, 2, 3):
            self.assertEqual(d.validate(degree)["widths"], [4+8*degree*i for i in range(4)])
            for step, flags in product(range(4), product(d.FLAGS, repeat=4)):
                job = d.build(step, *flags, degree=degree)
                self.assertEqual(dynamic(job), d.histogram(dict(d.plans(job))))

    def test_price_spread_keeps_every_feasible_set(self):
        for step, changed, mirror, exchange in product(range(4), d.FLAGS, d.FLAGS, d.FLAGS):
            tight, spread = [dict(d.plans(d.build(step, changed, mirror, exchange, option)))
                             for option in d.FLAGS]
            self.assertEqual(tight.keys(), spread.keys())
            best = d.SECOND if mirror != exchange else d.FIRST
            for anchor in (d.OLD, best):
                near = d.neighborhood(tight, anchor)
                self.assertEqual(len(near), 2)
                self.assertEqual(near, d.neighborhood(spread, anchor))
            self.assertEqual(sum(c == 64 for c in tight.values()), 1)
            self.assertEqual(sum(c == 64 for c in spread.values()), 1+2*step)

    def test_two_field_shortcut_and_always_feasible_old(self):
        for step, m, e, s in product(range(4), d.FLAGS, d.FLAGS, d.FLAGS):
            job = d.build(step, True, m, e, s)
            c, row_d = [job["streams"][i]["volume"]-110 for i in (2, 3)]
            costs = dict(d.plans(job))
            self.assertEqual(costs[d.OLD], 74)
            self.assertEqual(d.minima(costs), {d.FIRST if c*row_d > 0 else d.SECOND})

    def test_reject_illegal_reduction(self):
        job = d.build(0, True, False, False, False)
        job["streams"][2]["amount"] = 1
        with self.assertRaises(ValueError):
            list(d.plans(job))
