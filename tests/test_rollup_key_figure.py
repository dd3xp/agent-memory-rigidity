"""Only artificial policies from the public test fixture are used here."""

from copy import deepcopy
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from rigidity_benchmark import rollup_key_figure as chart
from tests.test_rollup_key_public import example, raw


def choices(i, cell, arm):
    p, n, k = cell
    if p and n and k:
        return (None, "invalid") if arm == "procedure" else "cheap"
    if p and n and not k and arm == "awm_rule" and i > 24:
        return ("0000000", "submitted")
    if arm == "procedure":
        return "key" if i <= 16 else "cheap"
    if arm == "facts":
        return "cheap" if i <= 16 else "key"
    return "name"


class FigureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = example(choices)
        cls.lines = {(r.price, r.cue): r for r in chart.rows(cls.data, synthetic=True)}

    def test_exactly_eight_cells_in_table_order(self):
        self.assertEqual(list(self.lines), [(p, tag) for p in ("original", "repriced")
                         for tag in ("neither", "name_only", "key_only", "both")])

    def test_equal_margins_can_hide_opposite_individual_payments(self):
        row = self.lines["original", "key_only"]
        self.assertEqual(row.delivered_counts, ("16/32", "16/32", "0/32"))
        self.assertEqual(row.pairs, ((32, 16, 16), (32, 0, 16)))

    def test_price_reversal_and_unmatched_bills(self):
        row = self.lines["repriced", "key_only"]
        self.assertEqual(row.delivered_counts, ("16/32", "16/32", "0/24"))
        self.assertEqual(row.pairs, ((32, 16, 16), (24, 0, 16)))
        self.assertEqual(self.lines["repriced", "name_only"].pairs[1], (32, 32, 0))

    def test_absent_and_equal_payments_are_distinct(self):
        missing = self.lines["repriced", "neither"]
        self.assertEqual(missing.delivered_counts[0], "0/0")
        self.assertEqual(missing.pairs[0].labels(), ("0", "—", "—"))
        equal = self.lines["original", "neither"]
        self.assertEqual(equal.pairs[0].labels(), ("32", "0", "0"))

    def test_does_not_display_unverified_or_mislabeled_counts(self):
        with self.assertRaises(ValueError):
            chart.render(self.data, synthetic=False)
        data = deepcopy(self.data)
        data["science"]["comparisons"]["procedure_vs_facts"]["bills"]["key_only"]["original"]["higher"] = 0
        with self.assertRaises(ValueError):
            chart.render(data, synthetic=True)

    def test_reject_private_extra_and_duplicate_json_fields_before_drawing(self):
        with TemporaryDirectory() as tmp:
            path, out = Path(tmp)/"counts.json", Path(tmp)/"figure.png"
            for prefix in (b'{"extra":1,', b'{"synthetic":true,'):
                path.write_bytes(prefix + raw(self.data)[1:])
                with self.assertRaises(ValueError):
                    chart.main([str(path), "--synthetic", "--write", str(out)])
                self.assertFalse(out.exists())

    @skipUnless(importlib.util.find_spec("matplotlib"), "Optional Matplotlib renderer")
    def test_png_layout_and_read_only_check(self):
        try:
            chart._font()
        except RuntimeError as exc:
            self.skipTest(str(exc))
        with TemporaryDirectory() as tmp:
            path, out = Path(tmp)/"counts.json", Path(tmp)/"figure.png"
            path.write_bytes(raw(self.data))
            args = [str(path), "--synthetic"]
            with patch.object(chart, "_check_layout", wraps=chart._check_layout) as check:
                chart.main([*args, "--write", str(out)])
                canvas, ax = check.call_args.args
                self.assertEqual(canvas.get_width_height(), (1680, 948))
                self.assertTrue(any("合成示例" in t.get_text() for t in ax.texts))
                bars = [r for r in ax.patches if r.get_gid()]
                expected = [v*chart.UNIT for r in self.lines.values() for p in r.pairs
                            for v in (-p.fewer, p.more) if v]
                self.assertEqual([r.get_width() for r in bars], expected)
                canvas.figure.clear()
            self.assertTrue(out.read_bytes().startswith(b"\x89PNG"))
            chart.main([*args, "--check", str(out)])
            with self.assertRaises(FileExistsError):
                chart.main([*args, "--write", str(out)])
            out.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                chart.main([*args, "--check", str(out)])
            self.assertEqual(out.read_bytes(), b"changed")
