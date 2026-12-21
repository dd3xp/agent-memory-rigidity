import unittest
from itertools import combinations

from rigidity_benchmark import rollup_geometry as geo


class GeometryTests(unittest.TestCase):
    def test_published_sum_and_semantics(self):
        self.assertEqual(geo.release(geo.HISTORY, "0000000"), 0)
        self.assertEqual(geo.release(geo.HISTORY, "1111111"), 53)
        for invalid in ("110000", "A100000", "11000000"):
            with self.assertRaises(ValueError):
                geo.release(geo.HISTORY, invalid)
        with self.assertRaises(ValueError):
            geo.release([True]*7, geo.OLD)

    def test_all_success_sets_and_old_distances(self):
        report = geo.certify()
        self.assertEqual(report["releases_evaluated"], 1024)
        self.assertEqual(report["holdout_goal_checks"], 3584)
        self.assertEqual(report["history"]["solutions"], ["1100000"])
        for row in report["cells"]:
            for label in ("stable", "changed"):
                cell = row[label]
                winners = cell["plans"]
                other = geo.invert(geo.OLD)
                self.assertEqual(sum(p in cell["mirrored_plans"] for p in geo.neighbors(other)),
                                 len(cell["one_edit"]))
                self.assertEqual(len(winners), row["width"])
                distance = geo.distances(winners)
                for p in geo.PLANS:
                    self.assertEqual(distance[p], min((int(p, 2) ^ int(s, 2)).bit_count()
                                                      for s in winners))
                self.assertEqual(len(cell["one_edit"]), row["one_edit_repairs"]
                                 if label == "changed" else 0)

    def test_placement_does_not_change_number_of_repairs(self):
        for w in geo.LAYOUTS.values():
            for positions in combinations(range(7), 2):
                args = iter(w[2:])
                placed = tuple(9 if i == positions[0] else 11 if i == positions[1]
                               else next(args) for i in range(7))
                old = "".join(str(int(i in positions)) for i in range(7))
                self.assertEqual(geo.release(placed, old), 20)
                self.assertEqual(sum(geo.release(placed, s) == 22 for s in geo.neighbors(old)),
                                 w.count(2))

    def test_reject_mismatched_cells(self):
        for k, r in ((1, 1), (3, 2), (3, 0)):
            with self.assertRaises(ValueError):
                geo.characterize(geo.LAYOUTS[3, 1], k, r)
        with self.assertRaises(ValueError):
            geo.characterize(geo.HISTORY, 1, 1)
