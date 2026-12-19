import unittest
from itertools import product

from rigidity_benchmark.inspection_policy import evaluate, policies, summarize
from rigidity_benchmark.mirror_design import BLOCKS, CELLS, LEVELS, STUDY


def example():
    return dict(gate="eligible", note_available=True, baseline_exact=1, baseline_work=10,
                prefix_work=2, facts={"exact": 1, "work": 8}, procedure={"exact": 0, "work": 9})


class PolicyTest(unittest.TestCase):
    def test_fallback_keeps_actual_failures_and_cost(self):
        row = dict(gate="not_inspected", note_available=True, baseline_exact=0, baseline_work=7)
        self.assertEqual(policies(row), ((0, 7), (0, 7)))
        self.assertEqual(policies(example() | {"note_available": False}), ((1, 10), (1, 10)))
        with self.assertRaises(ValueError):
            policies(row | {"procedure": {"exact": 1, "work": 9}})

    def test_cost_and_denominator(self):
        rows = [example(), example() | {"procedure": {"exact": 1, "work": 7}}]
        x = summarize(rows)
        self.assertEqual(x["delivery_delta"], -.5)
        self.assertEqual(x["work_delta"], 0)
        self.assertEqual(x["offer"]["joint_work"], 9)
        self.assertEqual(x["facts"]["joint_work"], 10)
        with self.assertRaises(ValueError):
            policies(example() | {"baseline_work": 8})

    def test_no_cherry_picking(self):
        rows = [example() | dict(block=b, cell=c, level=l, note_available=b == 1)
                for b, c, l in product(range(1, BLOCKS+1), CELLS, LEVELS)]
        data = evaluate(STUDY, rows)
        self.assertEqual(data["cells"]["BA"]["all"]["delivery_delta"], -1/BLOCKS)
        self.assertEqual(data["total"]["offered"], 16)
        for altered in (rows[1:], rows[1:]+[rows[1]]):
            with self.assertRaises(ValueError):
                evaluate(STUDY, altered)
