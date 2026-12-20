"""Exploratory widths use real within-history comparisons, never D as an F control."""
import unittest

from rigidity_benchmark import incumbent_design, reminder_design
from rigidity_benchmark.reminder_width import compute


def source(design, owners):
    result = dict(study=design.STUDY, blocks=[])
    for group in design.plan()["schedule"]:
        if group["owner"] not in owners:
            continue
        arms = {a: {} for a in design.ARMS}
        for t in group["sequence"]:
            goal, arm = t["goal"], t["arm"]
            stuck = arm == "record" or (arm == "note" and group["width"] == 4)
            if group["owner"] == 2:
                stuck = arm == "facts" and group["width"] == 4
            arms[arm][goal] = dict(slot=t["slot"], accepted_by="neither" if stuck else goal,
                                   direct=stuck or goal == "neither")
        result["blocks"].append(dict(group=group["name"], owner=group["owner"],
                                     width=group["width"], arms=arms))
    return result


class WidthTest(unittest.TestCase):
    def test_common_contrast_across_three_and_two_conditions(self):
        data = compute(source(incumbent_design, [1]), source(reminder_design, [1, 2]))
        self.assertEqual(3, data["combined"]["histories"])
        self.assertEqual(-1, data["v21"]["changed"]["four_minus_one"])
        self.assertEqual(0, data["v22"]["changed"]["four_minus_one"])
        changed = data["combined"]["changed"]
        self.assertEqual(-1/3, changed["four_minus_one"])
        self.assertEqual(2, changed["w_minus_f_less_favorable_at_four"])
        self.assertEqual(1, changed["w_minus_f_more_favorable_at_four"])
        self.assertEqual(6, changed["widths"][3]["n"])
        self.assertEqual(2, changed["widths"][3]["f_direct_loss"])
        self.assertEqual(4, changed["widths"][3]["w_direct_loss"])
        self.assertEqual(3, data["combined"]["stable"]["tied"])

    def test_missing_history_level_and_mismatched_slot_fail(self):
        prior = source(incumbent_design, [1])
        for missing in (False, True):
            later = source(reminder_design, [1])
            if missing:
                later["blocks"].pop()
            else:
                later["blocks"][0]["arms"]["note"]["east"]["slot"] = "wrong"
            with self.assertRaises(ValueError):
                compute(prior, later)

    def test_zero_eligibility_not_zero_effect(self):
        result = compute(source(incumbent_design, []), source(reminder_design, []))
        self.assertIsNone(result["combined"]["changed"]["four_minus_one"])
        self.assertIsNone(result["v22"]["stable"]["widths"][0]["workflow_advantage"])
