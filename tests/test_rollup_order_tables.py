"""Report all prices, moves, fees and withheld positions from synthetic counts only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research import rollup_order_tables as tables
from research.rollup_order_public import anonymous_counts, encode
from tests import test_rollup_order_review as fixture


class ReportTables(TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.AnonymousReview.setUpClass()
        cls.examples = fixture.AnonymousReview()

    def packet(self, *args, **kwargs):
        return encode(anonymous_counts(*self.examples.suite(*args, **kwargs)), synthetic=True)

    def test_paired_results_and_lost_delivery_penalty(self):
        cases = {(i, "changed", "procedure"): "HLL" for i in range(1, 6)}
        cases[6, "changed", "procedure"] = "LRL"
        cases[7, "changed", "procedure"] = "LNL"
        raw = self.packet(cases)
        text = tables.render(raw, synthetic=True)
        self.assertIn("仅用于离线测试", text)
        self.assertIn("| 36/36 | 5 | 2 | 29 | 3 | +8.3% | [3, 3] | 0.453125 |", text)
        self.assertIn("交付数下降", text)
        self.assertIn("共同交付中，贵转廉多于廉转贵", text)
        fee = self.examples.cache[6, "changed", "R"]["cost"]
        self.assertIn(f"| 改价 | 全部自写 | 紧邻前 | 36 | 34 | 0 | 1 | 1 | 748 | {fee} |", text)
        self.assertIn("| 改价 | 全部自写 | 在前→紧邻前 | 5 | 0 | 0 | 2 | 34 | 60 | -2 | "
                      f"{104-fee} − 2L | {(104-fee)//2} |", text)
        with self.assertRaises(ValueError):
            tables.render(raw, synthetic=False)

    def test_none_eligible_is_not_an_observed_zero(self):
        text = tables.render(self.packet(unwritten=range(1, 37)), synthetic=True)
        self.assertIn("没有合格经历", text)
        self.assertIn("| 0/36 | 0 | 0 | 0 | — | — | [-36, 36] | — |", text)
        self.assertIn("整组留空 432 个位置", text)
        self.assertNotIn("共同交付中，贵转廉多于廉转贵", text)
        self.assertNotIn("None", text)
        self.assertNotIn("0.0%", text)

    def test_cross_price_reversals_and_both_control_layers(self):
        cases = {(i, "changed", "procedure"): "HLL" for i in range(1, 7)}
        cases.update({(i, "stable", "procedure"): "LHL" for i in range(1, 7)})
        text = tables.render(self.packet(cases), synthetic=True)
        self.assertIn("支持低价交付增加", text)
        self.assertIn("| 全部自写 | 在前→紧邻前 | 0 / 0 / 0 | 0 / 30 / 0 | 6 / 0 / 0 |", text)
        for k in ("空材料", "示范动作"):
            self.assertIn(f"| {k} | 原价四次低价 |", text)
            self.assertIn(f"| 原价 | {k}层自写 | 紧邻后 | 18 |", text)
            self.assertIn(f"| 改价 | {k} | 紧邻后 | 0 | 0 | 0 | 0 | 18 |", text)
        for needle in ("在前→紧邻前", "在前→紧邻后", "紧邻前→紧邻后"):
            self.assertEqual(text.count(needle), 15)

    def test_loss_threshold_including_unattainable_and_exact_zero(self):
        for b, d, eq in [(8, -3, "8/3"), (-3, 2, "3/2"), (2, 1, "无"),
                         (0, -1, "0"), (0, 0, "任意"), (-3, 0, "无"), (None, None, "—")]:
            self.assertEqual(tables._line(dict(base_saved=b, more_delivered=d))[1], eq)

    def test_cli_refuses_overwrite_and_detects_change(self):
        raw = self.packet()
        with TemporaryDirectory() as path:
            folder = Path(path)
            source, target = folder/"sample.json", folder/"tables.md"
            source.write_bytes(raw)
            args = [str(source), "--synthetic"]
            tables.main([*args, "--write-new", str(target)])
            tables.main([*args, "--check", str(target)])
            with self.assertRaises(FileExistsError):
                tables.main([*args, "--write-new", str(target)])
            target.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                tables.main([*args, "--check", str(target)])
