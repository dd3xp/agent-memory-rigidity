"""Check both valid and degenerate numerical transformations."""
from copy import deepcopy
import unittest

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.openness47_twins import qualification, swap_job


class WorkflowTwins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build(dict(seed="4"*64, coins="01"*128))

    def test_exchange_preserves_roles_and_input(self):
        g = self.plan["schedule"][0]
        job = design.task(g, item=dict(width=8, changed=True))
        before = deepcopy(job)
        for mask in (1, 2, 3):
            twin, perm = swap_job(job, g["names"], mask)
            restored, _ = swap_job(twin, g["names"], mask)
            self.assertEqual(job, before)
            self.assertEqual(restored, before)
            self.assertEqual(sorted(perm), list(range(7)))
            self.assertEqual(sorted(design.feasible(job).values()), sorted(design.feasible(twin).values()))
            self.assertEqual([x["stream"] for x in job["streams"]], [x["stream"] for x in twin["streams"]])

    def test_refuse_unmatched_rows(self):
        g = self.plan["schedule"][1]
        job = design.task(g, item=dict(width=16, changed=False))
        x = next(r for r in job["streams"] if r["stream"] == g["names"][0])
        x["amount"] += 1
        for mask in (1, 0, 4, True):
            with self.assertRaises(ValueError):
                swap_job(job, g["names"], mask)

    def test_fixed_anchors_leave_no_other_solution_at_small_widths(self):
        result = qualification(self.plan)
        by_width = result["by_width"]
        self.assertEqual([r["blocks_with_changed_solutions"] for r in by_width[:2]], [0, 0])
        for row in by_width:
            self.assertEqual(sum(x["blocks"] for x in row["best_replacement_counts"]), 32)
        self.assertEqual(sum(x["blocks"] for x in result["simultaneous_at_8_and_16"]), 32)
        self.assertLessEqual(result["blocks_with_common_transform"],
                             min(r["blocks_with_changed_solutions"] for r in by_width[2:]))
