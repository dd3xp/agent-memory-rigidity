"""No external services. Paired width differences are computed inside each history."""
import unittest

from rigidity_benchmark.rebuild_design import GOALS
from rigidity_benchmark.rebuild_width import compute


def fixture():
    roster = [dict(owner=h, staged=h < 3) for h in range(1, 4)]
    grid = {}
    for h in (1, 2):
        for w in range(1, 5):
            for g in GOALS:
                grid[h, w, g] = dict(facts=dict(delivered=False),
                                     record=dict(delivered=(g != "neither" and w == 1)),
                                     note=dict(delivered=(h == 1 and w == 4)))
    return roster, grid


class RebuildWidth(unittest.TestCase):
    def test_same_owner_at_both_ends(self):
        data = compute(*fixture())
        a = data["stable"]["versus_record"]
        self.assertEqual((a["more_helpful"], a["tied"], a["less_helpful"]), (1, 1, 0))
        self.assertEqual(a["omitting"], {1: 0, 2: 1})
        b = data["changed"]["versus_record"]
        self.assertEqual(b["owner_profiles"], {1: [-1, 0, 0, 1], 2: [-1, 0, 0, 0]})
        self.assertEqual(b["four_minus_one"], 1.5)
        self.assertEqual(data["changed"]["versus_facts"]["four_minus_one"], .5)
        self.assertEqual(data["changed"]["levels"][0]["versus_record"]["losses"], 4)
        self.assertEqual(data["changed"]["levels"][3]["versus_record"]["gains"], 2)

    def test_no_owner(self):
        result = compute([dict(owner=1, staged=False)], {})
        self.assertIsNone(result["stable"]["versus_facts"]["four_minus_one"])
        self.assertIsNone(result["changed"]["levels"][0]["versus_record"]["workflow_minus_control"])

    def test_incomplete_grid(self):
        enrolled, grid = fixture()
        grid.pop((1, 3, "west"))
        with self.assertRaises(ValueError):
            compute(enrolled, grid)
