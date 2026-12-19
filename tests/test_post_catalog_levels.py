import unittest

from rigidity_benchmark.post_catalog_levels import by_level


def row(history, level, value):
    path = dict(immediate=0, exact=0, wrong=0, no_operation=1, repair_available=0, repaired=0, work=0)
    return {"cohort": history, "level": level, "world": "changed", "matched": True, "facts": path,
            "procedure": path | {"no_operation": 1-value, "exact": value}}


class LevelTest(unittest.TestCase):
    def test_support_does_not_change_when_counting_balanced_effects(self):
        rows = [row(1, l, int(l < 3)) for l in range(1, 5)] + [row(2, 4, 1)]
        result = by_level(rows, "changed")
        self.assertEqual(result["all"][3]["effect_pp"]["exact"], 50)
        self.assertEqual(result["complete"][3]["effect_pp"]["exact"], 0)
        self.assertEqual(result["by_history_complete"]["1"]["exact"]["upper_minus_lower"], -1)
        self.assertNotIn("2", result["by_history_complete"])
        self.assertIsNone(by_level(rows, "stable")["all"][0]["effect_pp"]["immediate"])

    def test_duplicates_do_not_count_as_complete(self):
        with self.assertRaises(ValueError):
            by_level([row(1, 1, 0)]*4, "changed")
