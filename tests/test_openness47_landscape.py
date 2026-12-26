from copy import deepcopy
import unittest

from rigidity_benchmark.openness47_design import build
from rigidity_benchmark.openness47_landscape import landscape


class LandscapeCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build(dict(seed="9"*64, coins="11"*128))

    def test_coverage_and_minimal_improvement(self):
        result = landscape(self.plan)
        self.assertEqual(result["arms_used"], 0)
        for cell in result["cells"]:
            width = cell["width"]
            for key in ["solutions_by_distance", "solutions_by_charge"]:
                self.assertEqual(sum(x["count"] for x in cell[key]), 32 * width)
            self.assertEqual(sum(x["tasks"] for x in cell["distinct_volumes"]), 32)
            if width == 1:
                self.assertEqual(cell["nearest_improvement"], [])
            elif width == 2:
                self.assertEqual(cell["nearest_improvement"],
                                 [dict(edits=6, largest_saving=12, tasks=32)])
            else:
                self.assertEqual(sum(x["tasks"] for x in cell["nearest_improvement"]), 32)
                for row in cell["nearest_improvement"]:
                    self.assertLessEqual(row["edits"], 6)
                    self.assertTrue(0 < row["largest_saving"] <= 12)

    def test_reject_nonregistered_width(self):
        plan = deepcopy(self.plan)
        plan["schedule"][0]["sequence"][0]["width"] = 10
        with self.assertRaises(ValueError):
            landscape(plan)
