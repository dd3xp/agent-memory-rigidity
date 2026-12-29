"""The same order can pass four times yet produce an avoidable cost gap."""

import json
import unittest

from research.paper import matched_delivery as md


def load(path):
    return json.loads(path.read_bytes())


class MatchedBills(unittest.TestCase):
    def test_intersection_is_smaller_than_either_screen(self):
        bills = md.calculate()["bills35"]
        row = bills["total"]
        self.assertEqual((row["originally_low"], row["delivered_after"]), (94, 94))
        self.assertEqual(row["intersection"], 92)
        self.assertEqual(row["intersection"], sum(row[k] for k in (
            "both_low", "both_old", "low_to_old", "old_to_low", "middle_to_low")))
        self.assertEqual((row["each_before"], row["facts_after"], row["self_after"]),
                         (2024, 2038, 2228))
        self.assertEqual((row["low_to_old"], row["old_to_low"]), (16, 0))
        self.assertEqual(row["gap_inside"], 16 * 12 - 2)
        self.assertEqual(row["gap_joint"], row["gap_inside"] + 12)
        self.assertEqual(row["gap_all"], row["gap_joint"] + 44 - 50)
        self.assertEqual([bills["widths"][w]["gap_inside"] for w in md.WIDTHS], [60, 58, 72])

    def test_an_unscreened_saving_cannot_be_assigned_to_the_intersection(self):
        full = load(md.SOURCE / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
        cell = full["scientific"]["assigned"]["cells"]["8-changed"]
        cross = full["price_response"]["assigned"]["8"]
        tr = cross["compared"][md.SELF]
        tr["other"] -= 1
        tr["both_adjust"] += 1
        with self.assertRaises(ValueError):
            md.priced_intersection(cell, cross)

    def test_missing_endpoint_cannot_be_counted_as_a_rejection(self):
        full = load(md.SOURCE / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
        cell = full["scientific"]["assigned"]["cells"]["2-changed"]
        cell["totals"][md.FACTS]["absent"] = 1
        with self.assertRaises(ValueError):
            md.priced_intersection(cell, full["price_response"]["assigned"]["2"])


class MaterialCoverage(unittest.TestCase):
    def test_at_least_one_delivery_does_not_imply_at_least_one_minimum(self):
        data = md.calculate()
        self.assertEqual(data["pairs35"][md.SELF], [256, 255, [94, 95]])
        self.assertEqual(data["pairs35"][md.LM], [256, 255, [94, 94]])
        self.assertEqual(data["pairs35"][md.RULE], [255, 255, [96, 96]])
        self.assertEqual(data["pairs35"]["awm_pair"], [256, 256, [95, 96]])

    def test_same_material_at_both_prices_is_stricter(self):
        data = md.calculate()["pairs31"]
        self.assertEqual(data["awm_pair"], [256, 256, [95, 95]])
        for arm in (md.SELF, md.LM, md.RULE):
            self.assertEqual(data[arm], [256, 256, [96, 96]])

    def test_known_missing_slot_is_never_replaced_by_a_rejection(self):
        panel = load(md.HERE / "both-prices.json")["gemini31"]
        p = panel["widths"]["16"]["arms"][md.LM]["stable"]
        p["unknown"], p["rejected"] = 0, 1
        with self.assertRaises(ValueError):
            md.coverage31(panel, load(md.SOURCE / "three-window-aggregates.json"))

    def test_forced_shared_rejection_is_not_assumed_without_the_joint_count(self):
        full = load(md.SOURCE / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
        cells = full["scientific"]["assigned"]["cells"]
        cells["1-changed"]["versus_facts"][md.RULE]["joint"] -= 1
        with self.assertRaises(ValueError):
            md.forced_coverage(cells)

    def test_middle_price_screen_is_required(self):
        full = load(md.SOURCE / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
        cross = full["price_response"]["assigned"]
        cross["8"]["compared"][md.LM]["other"] = 1
        with self.assertRaises(ValueError):
            md.check_stable_awm(load(md.HERE / "both-prices.json")["gemini35"], cross)

    def test_ambiguous_shared_rejection_is_not_a_certificate(self):
        full = load(md.SOURCE / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
        sub = load(md.HERE / "workflow-substitution.json")
        sub["bounds"]["double_rejection"] = [0, 1]
        with self.assertRaises(ValueError):
            md.coverage35(load(md.HERE / "both-prices.json")["gemini35"],
                          full["scientific"]["assigned"]["cells"],
                          full["price_response"]["assigned"], sub)

    def test_do_not_deduce_cross_price_overlap_if_rejection_survives_screen(self):
        partial = load(md.SOURCE / "three-window-aggregates.json")
        partial["joint"]["patterns"]["miss"] += 1
        with self.assertRaises(ValueError):
            md.coverage31(load(md.HERE / "both-prices.json")["gemini31"], partial)


if __name__ == "__main__":
    unittest.main()
