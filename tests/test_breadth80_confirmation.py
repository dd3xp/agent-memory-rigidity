import unittest
from unittest.mock import patch

from research.breadth80_cohort import exclusions, prior_exclusions
from research.breadth80_confirmation import formal_exclusions
from research.redistribution78_cohort import PROTOCOLS


class ReservationTests(unittest.TestCase):
    def test_development_and_live_indexes_include_all_screened_sheets(self):
        for d, total in (("route", 10556), ("schedule", 14894)):
            with self.subTest(domain=d):
                previous = prior_exclusions(d)
                development = exclusions(d)
                reserved = formal_exclusions(d)
                self.assertLess(previous, development)
                self.assertLess(development, reserved)
                self.assertEqual(len(reserved), total)
                for prefix, expected in (("", development - previous),
                                         ("calibration-", reserved - development)):
                    path = PROTOCOLS / f"breadth-v80-{prefix}{d}.sha256"
                    self.assertEqual(set(path.read_text("ascii").splitlines()), expected)

    def test_index_guard(self):
        with patch("research.breadth80_confirmation.FROZEN_SHA256", "0" * 64):
            self.assertRaises(ValueError, formal_exclusions, "route")
        self.assertRaises(ValueError, formal_exclusions, "other")


if __name__ == "__main__":
    unittest.main()
