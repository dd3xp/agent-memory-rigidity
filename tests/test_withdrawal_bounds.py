from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest

from rigidity_benchmark.runner import load
from rigidity_benchmark.withdrawal_bounds import bounds, paired_rows, summary, CONTRASTS


class PolicyBounds(unittest.TestCase):
    def test_unseen_reexposure_shared_outside_rejections(self):
        self.assertEqual(bounds(1, 0, None, False)["gate_minus_always"], [0, 0])
        self.assertEqual(bounds(0, 1, None, True)["gate_minus_always"], [0, 1])
        self.assertEqual(bounds(1, 0, None, True)["gate_minus_always"], [-1, 0])
        with self.assertRaises(ValueError):
            bounds(1, None, 1, False)

    def test_all_extrema_match_joint_enumeration(self):
        rows = [(0, 0, None, False), (1, 0, None, True), (1, 1, 0, True), (0, 1, None, False)]
        scenarios = []
        for x, y, z in product((0, 1), repeat=3):
            scenarios.append(dict(bare=2, once=2, gate=x+1+z, always=x+y+z))
        intervals = [bounds(*r) for r in rows]
        for contrast, (left, right) in CONTRASTS.items():
            values = [s[left]-s[right] for s in scenarios]
            self.assertEqual([sum(i[contrast][j] for i in intervals) for j in (0, 1)],
                             [min(values), max(values)])

    def test_published_grid_keeps_non_rejections_and_one_common_bare_arm(self):
        path = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/"release-v14-persistence"
        report = load(path/"result.json")
        rows = list(paired_rows(report))
        result = summary(rows)
        self.assertEqual(result["assignments"], 84)
        aligned, changed = (result["total"][k] for k in ("aligned", "outdated"))
        self.assertEqual(aligned["ranges"]["bare"], changed["ranges"]["bare"])
        self.assertEqual(aligned["ranges"]["gate_minus_always"], [0, 2])
        self.assertEqual(changed["ranges"]["gate_minus_always"], [9, 9])
        self.assertEqual(changed["ranges"]["once_minus_always"], [4, 19])
        self.assertEqual(changed["gate_minus_always_work"], -119040)
        self.assertIsNone(aligned["gate_minus_always_work"])
        self.assertEqual(aligned["unknown_work_differences"], 2)
        for key in ("aligned", "outdated"):
            self.assertEqual(sum(cell[key]["n"] for cell in result["menus"].values()), 84)
        report["episodes"][1] = deepcopy(report["episodes"][0])
        with self.assertRaises(ValueError):
            list(paired_rows(report))
