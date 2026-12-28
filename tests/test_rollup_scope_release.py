"""Constructed outcomes only, covering reception, pairing, label order and tariff direction."""

from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.rollup_scope_public import decode, encode, validate
from research.rollup_scope_release import artifacts, main
from research.rollup_scope_review import anonymous_counts
from research.rollup_scope_tables import both_prices, neutral_overlap, render
from rigidity_benchmark import openness47_design as layout
from rigidity_benchmark import rollup_scope_pairs as scores
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan


def _example(i, price, arm, label):
    # Exact opposite monetary effects of the same switches at the two tariffs.
    if arm == "procedure":
        if label == "record":
            return "other" if i < 24 else "reject"
        return "old" if i < 10 else "other" if i < 28 else "absent"
    if arm == "awm_rule":
        if label == "method":
            return "old" if 5 <= i < 14 else "other"
        return "old" if i in (20, 21) else "other"
    if label == "neutral" and price == "changed" and i == 29:
        return "unknown"
    return "old" if i < 7 else "other"


def _policy(i, price, arm, label):
    if arm == "procedure":
        return "old" if label == "method" else "other"
    if arm == "awm_rule":
        return "old" if label == "record" else "other"
    return "reject"


@lru_cache
def fixture(policy=_example):
    rows = []
    panels = {}
    for i, group in enumerate(replica()["schedule"]):
        panel = panels[i] = {}
        for p, changed in scores.PRICES.items():
            task = layout.task(group, item=dict(width=2, changed=changed))
            actions = {"unknown": None, "absent": execute_plan(task, None, "invalid")}
            for name, plan in (("old", layout.A), ("other", layout.B), ("reject", "0000000")):
                bits = layout.display(plan, group["names"])
                actions[name] = execute_plan(task, bits, "submitted")
            for a in scores.MATERIALS:
                for tag in scores.LABELS:
                    action = actions[policy(i, p, a, tag)]
                    panel[p, a, tag] = action
                    rows.append(dict(owner=i+1, cell=[p, tag], arm=a, result=action))
    return encode(anonymous_counts(rows, scores.evaluate(panels)), synthetic=True)


class PublicRelease(TestCase):
    def setUp(self):
        self.packet = decode(fixture(), synthetic=True)

    def test_reverse_tariff_and_overlap(self):
        prices = self.packet["data"]["summary"]["by_price"]
        self.assertEqual(neutral_overlap(prices["changed"], "changed"), (10, 0, 9, 2, 5, 0))
        self.assertEqual(neutral_overlap(prices["stable"], "stable"), (0, 10, 2, 9, 0, 5))
        checked = validate(self.packet, synthetic=True)
        for price, sign in (("changed", 1), ("stable", -1)):
            row = checked["bills"][price]["procedure_method_minus_record"]
            self.assertEqual((row["joint"], row["net"]), (24, sign*120))

    def test_same_bills_can_hide_disjoint_histories(self):
        def panel(shift):
            def model(i, price, arm, label):
                index = (i + (shift if price == "changed" else 0)) % 32
                return "old" if arm == "procedure" and label == "method" and index < 8 else "other"
            return decode(fixture(model), synthetic=True)["data"]["summary"]
        aligned, disjoint = panel(0), panel(8)
        self.assertEqual(aligned["by_price"], disjoint["by_price"])
        self.assertEqual(both_prices(aligned["stable_by_changed"]["procedure"]),
                         (32, 8, 0, -96, 96))
        self.assertEqual(both_prices(disjoint["stable_by_changed"]["procedure"]),
                         (32, 0, 0, -96, 96))

    def test_no_common_four_means_no_paired_tariff_bills(self):
        def model(i, price, arm, label):
            if label == "record" and (i < 16) == (price == "changed"):
                return "reject"
            return "old" if label == "method" else "other"
        packet = decode(fixture(model), synthetic=True)
        grid = packet["data"]["summary"]["stable_by_changed"]["facts"]
        self.assertEqual(both_prices(grid), (0, 0, 0, None, None))
        self.assertIn("| 只给事实 | 0 | — | — | — | — |", render(packet, synthetic=True))

    def test_known_zero_missing_and_both_extremes(self):
        packet = decode(fixture(_policy), synthetic=True)
        prices = validate(packet, synthetic=True)["bills"]
        for price, sign in (("changed", 1), ("stable", -1)):
            self.assertEqual(prices[price]["procedure_method_minus_record"]["net"], sign*384)
            self.assertEqual(prices[price]["awm_rule_method_minus_record"]["net"], -sign*384)
            self.assertEqual(prices[price]["awm_rule_neutral_minus_record"]["joint"], 32)
            self.assertEqual(prices[price]["procedure_neutral_minus_record"]["net"], 0)
            self.assertIsNone(prices[price]["facts_method_minus_record"]["net"])
        self.assertIn("| 0 | 0 | 0 | — | — | — | — |", render(packet, synthetic=True))

    def test_mode_unknown_and_duplicate_keys(self):
        with self.assertRaises(ValueError):
            decode(fixture(), synthetic=False)
        with self.assertRaises(ValueError):
            encode(self.packet["data"], synthetic=False)
        with self.assertRaises(ValueError):
            decode(fixture().replace(b"{", b'{"kind":"synthetic",', 1), synthetic=True)
        self.assertIn("有未知，停检", render(self.packet, synthetic=True))

    def test_unknown_fields_or_forged_bills_fail_closed(self):
        for path, value in (
                ((), {"id": 1}),
                (("arms", "facts", "labels", "neutral"), {"notes": ["unsafe"]}),
                (("arms", "facts", "labels", "record"), {"rejected_cost": 1}),
                (("arms", "procedure", "labels", "record"), {"rejected_cost": 800}),
                (("arms", "procedure", "pairs", "method_minus_record"), {"joint": 24.0}),
                (("vs_facts", "procedure"), {"adjusted": False}),
                (("procedure_minus_rule", "record"), {"extra": 0})):
            copy = deepcopy(self.packet)
            section = copy["data"]["summary"]["by_price"]["changed"]
            for key in path:
                section = section[key]
            section.update(value)
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate(copy, synthetic=True)

    def test_wrong_ranges_despite_consistent_contrast(self):
        # Swapping two entire contrast packets still passes each local p-value
        # check. The four original label margins must also match their bounds.
        data = self.packet["data"]
        results = data["summary"]["by_price"]["changed"]["vs_facts"]
        ranges = data["ranges"]["changed"]
        for pair in (results, ranges):
            pair["procedure"], pair["awm_rule"] = pair["awm_rule"], pair["procedure"]
        with self.assertRaises(ValueError):
            validate(self.packet, synthetic=True)

    def test_tables_are_complete_and_explicitly_synthetic(self):
        table = artifacts(fixture(), synthetic=True, tables_only=True)["TABLES.zh-CN.md"].decode()
        self.assertTrue(table.startswith("# 合成测试"))
        self.assertIn("575/576", table)
        self.assertEqual(table.count("左项 ↓ / 右项 →"), 24)
        self.assertEqual(table.count("原价 ↓ / 改价 →"), 3)
        self.assertEqual(table.count("自写改为案例 ↓ / 示范改为方法 →"), 2)
        self.assertEqual(table.count("有未知，停检"), 2)

    def test_no_overwrite_and_changed_table_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"example.json").write_bytes(fixture())
            out = root/"preview"
            args = [str(root/"example.json"), "--synthetic", "--tables-only"]
            main(args+["--write-new", str(out)])
            main(args+["--check", str(out)])
            with self.assertRaises(FileExistsError):
                main(args+["--write-new", str(out)])
            (out/"TABLES.zh-CN.md").write_text("changed", encoding="utf8")
            with self.assertRaises(ValueError):
                main(args+["--check", str(out)])
