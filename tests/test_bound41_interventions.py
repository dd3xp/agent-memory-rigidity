import unittest

from rigidity_benchmark.bound41_interventions import cost_delta, intervention


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.table = {(s, f, p): ("published" if p == 1 else "rejected", str(p))
                      for s in range(4) for f in (0, 1) for p in range(4)}

    def test_edit_direction_and_cost(self):
        for p, edits in ((0, ["west"]), (3, ["east"]), (2, ["east", "west"])):
            result = intervention(self.table, [0, 1], p, 1)
            self.assertEqual(result["edited_streams"], edits)
            self.assertEqual(result["other_routes_attempted"], 7)
        with self.assertRaises(ValueError):
            intervention(self.table, [0, 1], 1, 1)

    def test_route_only_rescue_invalidates_control(self):
        self.table[1, 0, 0] = ("published", "0")
        with self.assertRaises(ValueError):
            intervention(self.table, [0, 1], 0, 1)

    def test_cost_deltas_preserve_ties(self):
        self.assertEqual(cost_delta([(1, -1), (2, 0), (3, 5)]),
                         dict(n=3, fewer_output=1, median_output_delta=0, input_delta=6, output_delta=4))
