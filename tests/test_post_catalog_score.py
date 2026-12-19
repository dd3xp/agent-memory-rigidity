"""The two independent call-order bits per complete level are separate flips."""
from itertools import product
import unittest

from rigidity_benchmark.post_catalog_score import contrast, score, sharp_null


def pair(h, level, world, x, y):
    return {"cohort": h, "level": level, "world": world, "gate": "eligible",
            "facts": {"immediate": x}, "procedure": {"immediate": y}}


class ContrastTest(unittest.TestCase):
    def test_empty_and_incomplete(self):
        a = contrast([pair(1, 1, "stable", 0, 1), pair(1, 2, "changed", 1, 0)])
        self.assertEqual(a["common_strata"], 0)
        self.assertEqual(a["all_eligible"], {"stable": 1, "changed": 1})
        self.assertIsNone(a["history_mean"]["contrast"])
        self.assertIsNone(a["sharp_null"])

    def test_zero_effect_is_estimable(self):
        a = contrast([pair(1, 1, w, 1, 1) for w in ("stable", "changed")])
        self.assertEqual(a["histories"], 1)
        self.assertEqual(a["history_mean"]["contrast"], 0)
        self.assertEqual(a["sharp_null"]["p_two_sided"], 1)
        self.assertIsNone(a["leave_one_history_out"])

    def test_history_weight_and_two_rule_signs(self):
        rows = [pair(1, 1, "stable", 0, 1), pair(1, 1, "changed", 1, 0)]
        rows += [pair(2, l, w, 1, int(l > 1 or w == "changed"))
                 for l, w in product(range(1, 5), ("stable", "changed"))]
        rows += [pair(3, 1, "changed", 1, 0)]
        a = contrast(rows)
        self.assertEqual(a["histories"], 2)
        self.assertEqual(a["common_strata"], 5)
        self.assertEqual(a["history_mean"], {"stable": 0.375, "changed": -0.5, "contrast": 0.875})
        self.assertEqual(a["stratum_weighted"], 0.2)
        self.assertEqual(a["leave_one_history_out"], [-0.25, 2])
        self.assertEqual(a["sharp_null"]["weighted_sum"], 21)
        self.assertEqual(a["sharp_null"]["denominator"], 24)
        self.assertEqual(a["sharp_null"]["permutations"], 8)
        self.assertEqual(a["sharp_null"]["extreme"], 4)
        with self.assertRaises(ValueError):
            contrast(rows + [rows[0]])

    def test_enumeration_including_ties_and_cancellation(self):
        blocks = [[(1, -1)], [(-1, 1), (1, 1), (0, 1)], [(1, 0), (0, 0), (0, -1), (1, 0)]]
        weights = [12, 12, -4, -4, 4, -4, -4, 3, 3, 3]
        brute = [sum(s*w for s, w in zip(signs, weights)) for signs in product((-1, 1), repeat=10)]
        result = sharp_null(blocks)
        self.assertEqual(result["weighted_sum"], sum(weights))
        self.assertEqual(result["extreme"], sum(abs(v) >= abs(sum(weights)) for v in brute))
        self.assertEqual(result["permutations"], len(brute))

    def test_final_recovery_excluded_from_immediate_score(self):
        branch = {"second_end": 2, "immediate": False,
                  "states": [{"trace_position": 1}, {"trace_position": 2}],
                  "result": {"exact": True, "charged_work": 1000, "additional_work": 232,
                             "trace": [{"status": "materialized", "action": ["lookup", "replay_then_select"]},
                                       {"status": "materialized", "action": ["lookup", "select_then_replay"]},
                                       {"status": "published"}]}}
        s = score("changed", {"charged_work": 768, "trace": [{}]}, branch)
        self.assertEqual(s["class"], "wrong_unfinished")
        self.assertEqual((s["wrong"], s["immediate"], s["exact"]), (1, 0, 1))
