import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from research.paper import price_ladders as L
from research.paper.ladder_counts import reduce_panel

LOW = (0, 0)
MID = (0, 6)
HIGH = (1, 12)


class PriceLadders(unittest.TestCase):
    def test_complete_and_missing_are_distinct(self):
        data = reduce_panel([[HIGH, HIGH, HIGH], [LOW, MID, LOW], [LOW, None, None]])
        self.assertEqual(data["available"]["2"]["n"], 3)
        self.assertEqual(data["common"]["2"]["n"], 2)
        self.assertEqual(data["contrasts"]["3-4"]["lower"], 1)
        self.assertEqual(data["contrasts"]["3-4"]["exit"], 0)
        self.assertEqual(data["contrasts"]["2-4"]["equal"], 2)
        self.assertEqual(L._missing(data)["net_old_if_completed"], [1, 5])
        self.assertEqual(L._missing(data)["gap_if_all_missing_jointly_delivered"], [18, 66])

    def test_margins_allow_different_histories(self):
        stay = reduce_panel([[HIGH, HIGH, HIGH], [LOW, LOW, LOW]])
        swap = reduce_panel([[HIGH, LOW, HIGH], [LOW, HIGH, LOW]])
        self.assertEqual(stay["available"], swap["available"])
        a, b = map(L.matching_bounds, (stay, swap))
        self.assertEqual(a["margins_only"], b["margins_only"])
        self.assertEqual(a["histories_ever_old_margins_only"], [1, 2])
        self.assertEqual(a["histories_ever_old_with_contrasts"], [1, 1])
        self.assertEqual(b["histories_ever_old_with_contrasts"], [2, 2])

    def test_three_consistent_pairwise_margins_can_be_jointly_impossible(self):
        stay = reduce_panel([[HIGH, HIGH, HIGH], [LOW, LOW, LOW]])
        swap = reduce_panel([[HIGH, LOW, LOW], [LOW, HIGH, HIGH]])
        stay["contrasts"]["2-4"] = swap["contrasts"]["2-4"]
        with self.assertRaises(ValueError):
            L.matching_bounds(stay)

    def test_not_all_excess_is_old(self):
        panel = reduce_panel([[LOW, MID, HIGH]])
        self.assertEqual(panel["common"]["3"]["old"], 0)
        self.assertEqual(panel["common"]["3"]["interior"], 1)
        self.assertEqual(panel["contrasts"]["2-3"]["higher"], 1)
        self.assertEqual(panel["contrasts"]["2-3"]["enter"], 0)
        self.assertEqual(panel["contrasts"]["3-4"]["enter"], 1)

    def test_reject_impossible_prices_and_false_hits(self):
        for row in ([MID, LOW, LOW], [LOW, (0, 12), HIGH], [HIGH, (1, 2), MID],
                    [LOW, (0, 3), LOW], [LOW, None]):
            with self.subTest(row=row), self.assertRaises(ValueError):
                reduce_panel([row])

    def test_linear_margin_bounds(self):
        design = {"planned": 6, "changed_operations": {"3": 2, "4": 4}}
        self.assertEqual(L.distance_bounds(design, [3, 3]), {"3": [0, 2], "4": [1, 3]})

    def test_check_public_file_reproduction(self):
        L.verify()
        stats = json.loads(L.calculate()["uncertainty.json"])
        partial = stats["v45_up"]
        self.assertEqual(partial["unobserved_pairs"], 2)
        self.assertEqual(partial["net_old_if_completed"], [4, 8])
        self.assertEqual(partial["gap_if_all_missing_jointly_delivered"], [54, 102])
        self.assertEqual(stats["v46_up"]["histories_ever_old_with_contrasts"], [0, 0])
        self.assertEqual(stats["v46_same"]["histories_ever_old_with_contrasts"], [3, 3])

    def test_reject_incompatible_original_totals(self):
        reader = L._read

        def modified(root, path):
            payload = deepcopy(reader(root, path))
            if path == L.PILOT / "opportunities.csv":
                payload[0]["note_costly_old"] = "0"
            return payload

        with patch.object(L, "_read", modified), self.assertRaises(ValueError):
            L.calculate()


if __name__ == "__main__":
    unittest.main()
