"""Chinese tables, empty denominators and reproduction checks using only fake answers."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.rollup_key_report import main, render
from tests.test_rollup_key_public import example, raw


class ReportTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = example(lambda o, c, a: "key" if a == "procedure" else "cheap")
        cls.tables = render(cls.data, synthetic=True)

    def test_table_shapes_and_direction_are_explicit(self):
        self.assertTrue(self.tables.startswith("# v66 两解任务 · 模拟示例 · 无实测结果"))
        self.assertIn("字段方向占优，达到额外支出判据", self.tables)
        self.assertIn("| 自写流程 | 原价 | 128 | 64 | 3584 | 0 | 0 | 0 |", self.tables)
        self.assertIn("| 自写流程 对 事实 | 两档合计 | 256 | 128 | 0 | 1536 | 64/0 | 64/0 | 768 至 1536 |", self.tables)
        self.assertIn("| 自写流程 | 按旧字段 | 32 | 32 | 32 | 0 | 0 | 0 |", self.tables)
        self.assertIn("| 自写流程 对 AWM 规则示范 | 字段 | 32/0/0 | 1 |", self.tables)
        sizes = []
        for section in self.tables.split("\n## ")[1:]:
            lines = [line for line in section.splitlines() if line.startswith("|")]
            sizes.append(len(lines)-2)
            self.assertEqual(len({line.count("|") for line in lines}), 1)
        self.assertEqual(sizes, [6, 6, 8, 24, 6, 15, 12, 9, 3, 18, 18])

    def test_changing_price_uses_the_same_physical_roles_and_flips_the_tariff(self):
        self.assertIn("| 自写流程 对 事实 | 原价 → 改价 | 128 | 0 | 0/0/128 | 0 | 128/0/0 | 128 |", self.tables)
        self.assertIn("| 自写流程 对 事实 | 改价换字段 | 64 | 0 | 64/0/0 | 0 | 0/0/64 | 64 |", self.tables)
        self.assertIn("| 自写流程 对 事实 | 原价换流名 | 64 | 0 | 0/0/64 | 0 | 0/0/64 | 0 |", self.tables)

    def test_missing_pairs_are_distinct_from_zero_net(self):
        data = example(lambda i, c, a: (None, "blocked") if a == "procedure" else "cheap")
        text = render(data, synthetic=True)
        self.assertIn("| 自写流程 对 事实 | 原价 | 都指低价 | 0 | 0 | 0 | 0 | — |", text)
        self.assertIn("| AWM 规则示范 对 事实 | 原价 | 都指低价 | 32 | 0 | 0 | 32 | 0 |", text)
        self.assertIn("| 自写流程 对 事实 | 两档合计 | 0 | 0 | 0 | — | 0/0 | 0/0 | — |", text)
        self.assertIn("| 自写流程 | 原价 | 0 | 0 | 0 | 0 | 0 | 128 |", text)
        self.assertIn("没有一种线索同时达到", text)

    def test_sensitivity_flag_survives_an_all_positive_sign_count(self):
        # Each focus history switches with the old name but misses one order.
        data = example(lambda i, c, a: "cheap" if a != "procedure" else
                       (None, "invalid") if c == (False, 0, 0) else "name")
        text = render(data, synthetic=True)
        self.assertIn("对未交付敏感", text)
        self.assertIn("没有一种线索同时达到", text)
        self.assertIn("| 自写流程 | 0 | 32 | 0 | 32 | 0 | 0 | 0 |", text)

    def test_presentation_is_invariant_to_json_key_order(self):
        other = json.loads(raw(self.data))
        self.assertEqual(render(other, synthetic=True), self.tables)
        with self.assertRaises(ValueError):
            render(other, synthetic=False)
        other["science"]["conclusion"]["leading"] = "invalid"
        with self.assertRaises(ValueError):
            render(other, synthetic=True)

    def test_command_creates_once_and_detects_edits(self):
        with TemporaryDirectory() as folder:
            source = Path(folder)/"example.json"
            path = Path(folder)/"result.md"
            source.write_bytes(raw(self.data))
            main([str(source), "--synthetic", "--write", str(path)])
            self.assertEqual(path.read_bytes(), self.tables.encode())
            main([str(source), "--synthetic", "--check", str(path)])
            with self.assertRaises(FileExistsError):
                main([str(source), "--synthetic", "--write", str(path)])
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                main([str(source), "--synthetic", "--check", str(path)])
            self.assertEqual(path.read_bytes(), b"changed")

    def test_no_partial_output_on_unknown_input_or_wrong_mode(self):
        with TemporaryDirectory() as folder:
            source = Path(folder)/"example.json"
            path = Path(folder)/"result.md"
            for obj, mode in ((self.data, "--settled"), (dict(self.data, other="hidden"), "--synthetic")):
                source.write_bytes(raw(obj))
                with self.assertRaises(ValueError):
                    main([str(source), mode, "--write", str(path)])
                self.assertFalse(path.exists())
