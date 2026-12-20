from itertools import product
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark.competing_loss_control import contribution, lost_direction, screen


def case(initial, east, west):
    def row(value):
        return dict(delivered=value == 0, order=value, route=None if value is None else "same")
    return contribution(dict(none=row(initial), matched=row(0), east=row(east), west=row(west)))


class CompetingLoss(TestCase):
    def test_identical_losses_can_have_three_directions(self):
        for east, west, direction in [(2, 1, 2), (1, 2, -2), (2, 2, 0)]:
            observed = case(0, east, west)
            self.assertEqual(observed["losses"], 2)
            self.assertEqual(observed["signed"], direction)

    def test_never_credit_a_missing_baseline_or_unpublished_result(self):
        for east, west in product((0, 1, 2, 3, None), repeat=2):
            self.assertEqual(lost_direction(False, east, west), 0)
            self.assertEqual(lost_direction(True, east, west), -lost_direction(True, west, east))
        self.assertEqual(case(0, None, 3)["losses"], 2)
        self.assertEqual(case(0, None, 3)["signed"], 0)

    def test_rescues_are_not_overwritten(self):
        self.assertEqual(case(1, 0, 0)["gains"], 2)
        self.assertEqual(case(1, 0, 0)["matched_gains"], 1)
        self.assertEqual(case(0, 2, 0)["identical_own"], 1)

    def test_v28_has_different_baseline(self):
        path = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/"release-v28-competing"
        result = screen(path)
        self.assertTrue(result["no_history_baseline"])
        self.assertEqual(result["denominator"], 64)
        self.assertEqual([result["total"][k] for k in ("baseline", "own", "other", "signed")], [13, 11, 1, 10])
        self.assertEqual([result["total"][k] for k in ("identical_own", "identical_other")], [6, 1])
        self.assertEqual(sum(r["signed"] for r in result["panels"].values()), 10)
