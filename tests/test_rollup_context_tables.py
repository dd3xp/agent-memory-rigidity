"""Public v68 tables from invented panels. No archived or pending responses."""
from copy import deepcopy
from unittest import TestCase

from research.rollup_context_public import decode, encode
from research.rollup_context_tables import render, retained_bounds
from tests.test_rollup_context_review import identical_visible_totals, make, synthetic


def packet(data):
    return decode(encode(data, synthetic=True), synthetic=True)


def generated(policy):
    return packet(synthetic(make(policy)))


def hidden_stable_allocation(overlap):
    """All public counts agree. Which stable ties are cheap can still differ."""
    def policy(i, price, arm, layout):
        if arm != "procedure":
            return "old" if price == "stable" else "other"
        if price == "stable":
            return "old" if (i < 16) == overlap else "other"
        return "old" if i < 16 and layout != "near" else "other"

    return generated(policy)


class PublicPriceTables(TestCase):
    def test_tied_stable_does_not_identify_preserved_optimality(self):
        # Either all 16 corrected histories were optimal at both original-price layouts,
        # or none were, with identical tables including the four-way histograms.
        yes = hidden_stable_allocation(True)
        no = hidden_stable_allocation(False)
        self.assertEqual(yes, no)
        text = render(yes, synthetic=True)
        self.assertIn("| 自写流程 | 移动副本 | 32 | 0 | 0 | 0 | 0 | [0, 16] | 0 | +192 |", text)
        self.assertEqual(text, render(no, synthetic=True))

    def test_all_tied_and_corrected_subsets(self):
        # Independently enumerate overlaps using bitsets; non-ties can be ignored.
        for n in range(8):
            for cheap in range(n+1):
                original = (1 << cheap) - 1
                stable = {"transitions": {"old": {"old": cheap}, "other": {"other": n-cheap}}}
                for count in range(n+1):
                    choices = [(mask & original).bit_count() for mask in range(1 << n)
                               if mask.bit_count() == count]
                    grid = {"0": {"-1": count, "0": n-count}}
                    self.assertEqual(retained_bounds(grid, stable), (min(choices), max(choices)))
        with self.assertRaises(ValueError):
            retained_bounds({"0": {"0": 0}}, stable)

    def test_same_votes_different_sources(self):
        x, y = [render(packet(identical_visible_totals(b)), synthetic=True) for b in (True, False)]
        self.assertIn("| 增加副本 | 正 | 20 | 0 | 0 | 20 |", x)
        self.assertIn("| 增加副本 | 正 | 15 | 5 | 0 | 20 |", y)
        self.assertIn("| 增加副本 | 反 | 0 | 5 | 0 | 5 |", x)
        self.assertIn("| 增加副本 | 反 | 5 | 0 | 0 | 5 |", y)
        self.assertIn("| 自写相对省钱", x)
        self.assertIn("| 自写相对省钱", y)
        self.assertEqual(x.count("左项 ↓ / 右项 →"), 36)
        self.assertEqual(y.count("原价 ↓ / 改价 →"), 6)

    def test_tariff_directions_for_fully_paid_histories(self):
        def policy(i, price, arm, layout):
            destination = layout == "near"
            if i < 8:
                old = destination == (price == "stable")          # saves twice
            elif i < 11:
                old = destination == (price == "changed")         # loses twice
            elif i < 16:
                old = not destination                             # old to other
            elif i < 18:
                old = destination                                 # other to old
            else:
                old = price == "stable"
            return "old" if old else "other"

        out = render(generated(policy), synthetic=True)
        self.assertIn("| 空材料 | 增加副本 | 32 | 8 | 3 | 5 | 2 | [0, 0] | +24 | +96 |", out)
        self.assertIn("| 原价 | 示范动作 | 在前 − 在旁 | 32 | 0 | 0 | 8 | 14 | 10 | +24 |", out)
        self.assertIn("| 改价 | 自写流程 | 无副本 − 在旁 | 32 | 0 | 0 | 5 | 14 | 13 | +96 |", out)

    def test_no_claim_from_demo_harm_or_reverse(self):
        def demo(i, price, arm, tag):
            return "old" if arm == "awm_rule" and tag == "near" else "other"

        def reverse(i, price, arm, tag):
            return "old" if arm == "procedure" and tag == "near" else "other"

        text = render(generated(demo), synthetic=True)
        self.assertIn("差值减小，未满足节省判据", text)
        self.assertNotIn("| 自写相对省钱", text)
        self.assertIn("差值增加", render(generated(reverse), synthetic=True))

    def test_opposing_switches_make_one_vote_per_history(self):
        def flip(i, price, arm, tag):
            return "old" if (arm == "procedure") == (tag != "near") else "other"

        text = render(generated(flip), synthetic=True)
        self.assertIn("| 增加副本 | 正 | 0 | 0 | 32 | 32 |", text)
        self.assertIn("| 改价 | 增加副本 | 32 | 0 | 0 | 0 | 0 | 32 | +64 | [64, 64] | +384 | -384 |", text)
        self.assertNotIn("| 自写相对省钱", text)

    def test_missing_vs_no_direction_vs_no_delivery(self):
        def early_rejection(i, price, arm, tag):
            return "reject" if i == 0 and arm == "procedure" and tag == "early" else "old"

        out = render(generated(early_rejection), synthetic=True)
        self.assertIn("| 改价 | 自写流程 | 在前 − 在旁 | 31 | 0 | 1 | 0 | 31 | 0 | 0 |", out)
        self.assertIn("| 自写流程 | 移动副本 | 31 |", out)
        self.assertIn("无方向票", out)
        for status, expected in (("missing", "有未知，停检"), ("reject", "无四次交付")):
            data = generated(lambda *_: status)
            text = render(data, synthetic=True)
            self.assertEqual(text.count(expected), 2)
            self.assertIn("| 自写流程 | 移动副本 | 0 | 0 | 0 | 0 | 0 | [0, 0] | — | — |", text)

    def test_privacy_and_synthetic_boundary(self):
        data = generated(lambda *_: "other")
        before = deepcopy(data)
        text = render(data, synthetic=True)
        self.assertEqual(before, data)
        self.assertTrue(text.startswith("# 合成测试"))
        with self.assertRaises(ValueError):
            render(data, synthetic=False)
        data["data"]["summary"]["details"] = "unexpected field"
        with self.assertRaises(ValueError):
            render(data, synthetic=True)
