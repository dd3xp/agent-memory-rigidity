"""The provisional presentation design must survive relabelling of fee columns."""
import unittest

from research import feasibility77_order as layout
from rigidity_benchmark import feasibility77_design as d


class Presentation(unittest.TestCase):
    def test_separate_streams_and_round_trip(self):
        rows = {k: layout.template(k, d.FIXTURE_SEED) for k in d.FIELDS}
        self.assertNotEqual(rows["route"], rows["schedule"])
        for domain, orders in rows.items():
            self.assertEqual(orders, layout.template(domain, d.FIXTURE_SEED))
            layout.verify(orders)
            for i in (1, 2, 96):
                f = d.make_family(domain, d.FIXTURE_SEED, i)
                before = layout.indices(domain, f, orders[i % 64])
                for row in f["tests"]:
                    row.reverse()
                after = layout.indices(domain, f, orders[i % 64])
                self.assertEqual(after, tuple((t, 1-p, arm) for t, p, arm in before))

    def test_fails_closed_on_repeated_or_unbalanced_slots(self):
        orders = list(layout.template("route", d.FIXTURE_SEED))
        self.assertRaises(ValueError, layout.verify, orders[:-1])
        orders[0] = tuple(reversed(orders[0]))
        self.assertRaises(ValueError, layout.verify, orders)

    def test_rejects_uncrossed_fees(self):
        f = d.make_family("schedule", d.FIXTURE_SEED, 1)
        f["tests"][1].reverse()
        self.assertRaises(ValueError, layout.indices, "schedule", f, layout.CELLS)
