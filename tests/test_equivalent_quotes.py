"""Controls for a visible quote edit with constant cost on *every* plan."""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import equivalent_quotes as eq


def prices(spec):
    return [tuple(r["prices"][k] for k in eq.ORDERS) for r in spec["streams"]]


def totals(spec):
    return tuple(sum(row[choice] for row, choice in zip(prices(spec), bits, strict=True))
                 for bits in product(range(2), repeat=7))


class QuoteTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = json.loads((eq.ROOT/eq.STUDY/"plan.json").read_bytes())["schedule"]
        cls.bank = eq.blocks()

    def task(self, group=None, changed=False):
        g = group or self.schedule[0]
        return eq.task(self.bank[g["owner"]-1], g, item=dict(ledger="growing", width=4, changed=changed))

    def test_reproduce_without_decision_data(self):
        data = eq.qualification()
        self.assertEqual(json.loads(eq.RECORD.read_bytes()), json.loads(json.dumps(data)))
        self.assertEqual(18432, data["comparisons_to_source"])
        self.assertEqual(0, data["model_calls"])

    def test_row_and_column_counts(self):
        for group in self.schedule:
            source = self.task(group)
            saved = deepcopy(source)
            left, right = eq.twins(source)
            self.assertEqual(saved, source)
            for v in left, right:
                self.assertEqual(totals(v), totals(source))
            p, q = prices(left), prices(right)
            self.assertNotEqual(p, q)
            self.assertEqual([Counter(c) for c in zip(*p)], [Counter(c) for c in zip(*q)])
            self.assertEqual(Counter(map(frozenset, p)), Counter(map(frozenset, q)))
            self.assertEqual(8, sum(a != b for row, other in zip(p, q) for a, b in zip(row, other)))

    def test_commutes_with_tariff_reversal(self):
        for g in self.schedule:
            original = eq.twins(self.task(g))
            flipped = eq.twins(self.task(g, True))
            for before, after in zip(original, flipped):
                self.assertEqual([pair[::-1] for pair in prices(before)], prices(after))

    def test_display_order_independence(self):
        src = self.task()
        reversed_src = deepcopy(src)
        reversed_src["streams"].reverse()
        for a, b in zip(eq.twins(src), eq.twins(reversed_src)):
            self.assertEqual(prices(a), prices(b)[::-1])

    def test_zero_sum_alone_is_insufficient(self):
        src = self.task()
        rows = sorted(src["streams"], key=lambda r: r["stream"])
        step = {1: iter((1, -1)), 2: iter((1, -1)), 3: iter((0, 0)), 0: iter((0,))}
        shift = [next(step[abs(r["prices"][eq.ORDERS[0]]-4)]) for r in rows]
        x = eq._apply(src, shift)
        y = eq._apply(src, [-d for d in shift])
        self.assertEqual(totals(x), totals(y))
        self.assertEqual(eq._hist(prices(x)), eq._hist(prices(y)))
        with self.assertRaisesRegex(ValueError, "Unbalanced"):
            eq.verify(src, x, y)

    def test_identical_margins_can_mask_changed_costs(self):
        src = self.task()
        left, right = eq.twins(src)
        for r in left["streams"] + right["streams"]:
            r["prices"] = dict(zip(eq.ORDERS, reversed([r["prices"][k] for k in eq.ORDERS])))
        with self.assertRaisesRegex(ValueError, "charge"):
            eq.verify(src, left, right)

    def test_nuisance_edits_are_rejected(self):
        src = self.task()
        x, y = eq.twins(src)
        x["streams"][0]["volume"] += 1
        with self.assertRaisesRegex(ValueError, "Nonprice"):
            eq.verify(src, x, y)
        with self.assertRaisesRegex(ValueError, "source geometry"):
            eq.twins(y)
        broken = deepcopy(src)
        broken["streams"][0]["prices"][eq.ORDERS[0]] = 8
        with self.assertRaisesRegex(ValueError, "Invalid quote"):
            eq.twins(broken)

    def test_there_is_exactly_one_pair(self):
        for g in self.schedule:
            for changed in (False, True):
                self.assertEqual(eq.shift_space(self.task(g, changed)),
                                 dict(equal_totals=195, same_histogram_as_source=1,
                                      margin_classes=194, matched_twins=1))
