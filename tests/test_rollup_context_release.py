"""Independent price-by-price accounting on synthetic panels, with no trial access."""
from copy import deepcopy
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from research.rollup_context_figure import ORDER, paired_prices, render
from research.rollup_context_public import encode
from research.rollup_context_release import artifacts, main
from tests.test_rollup_context_tables import generated


def counterexample(i, price, arm, tag):
    # Saving at one price is exactly offset by losses at the other.
    if arm == "procedure":
        return "old" if tag != "near" and i < 10 else "other"
    if arm == "awm_rule" and i == 0 and tag == "early" and price == "changed":
        return "reject"
    if arm == "facts" and i == 1 and tag == "near" and price == "stable":
        return "reject"
    return "other"


def setup_graphics():
    if find_spec("matplotlib") is None:
        return False
    from rigidity_benchmark.rollup_key_figure import _font
    try:
        _font()
    except RuntimeError:
        return False
    return True


class ContextChart(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packet = generated(counterexample)
        cls.raw = encode(cls.packet["data"], synthetic=True)

    def test_three_populations_and_tariff_sign(self):
        s = self.packet["data"]["summary"]
        rows = s["stable_by_changed"]
        proc = paired_prices(rows["procedure"]["early"])
        self.assertEqual(proc.comparable, 32)
        self.assertEqual((proc.net(0), proc.net(1)), (-120, 120))
        self.assertEqual(paired_prices(rows["facts"]["early"]).comparable, 31)
        joint = s["by_price"]["changed"]["gaps"]["early"]
        self.assertEqual(joint["effect"]["four_delivered"], 31)
        self.assertEqual(joint["on_four"]["procedure"]["left_extra_cost"], 108)

    def test_operations_recounted_without_old_choice_labels(self):
        rng = Random(72811)
        panels = {}
        for i, p, a, k in product(range(32), ("stable", "changed"), ORDER,
                                  ("compact", "early", "near")):
            panels[i, p, a, k] = rng.choice(["old", "other", "old", "other", "reject", "missing"])
        summary = generated(lambda *keys: panels[keys])["data"]["summary"]
        for a, k in product(ORDER, ("compact", "early")):
            row = paired_prices(summary["stable_by_changed"][a][k])
            bills = []
            for i in range(32):
                differences = []
                for price, cheap in (("stable", "old"), ("changed", "other")):
                    charges = [22 if v == cheap else 34 for t in (k, "near")
                               if (v := panels[i, price, a, t]) in ("old", "other")]
                    if len(charges) == 2:
                        differences.append(charges[0]-charges[1])
                if len(differences) == 2:
                    bills.append(differences)
            self.assertEqual(row.comparable, len(bills))
            for p in (0, 1):
                self.assertEqual(row.saved[p], sum(v[p] > 0 for v in bills))
                self.assertEqual(row.spent[p], sum(v[p] < 0 for v in bills))
                self.assertEqual(row.net(p), sum(v[p] for v in bills) if bills else None)

    def test_no_comparable_orders_is_distinct_from_zero(self):
        def no_overlap(i, price, arm, tag):
            return "old" if (i < 16) == (price == "changed") else "reject"

        for model, expected in ((no_overlap, None), (lambda *_: "old", 0)):
            matrix = generated(model)["data"]["summary"]["stable_by_changed"]["facts"]["compact"]
            row = paired_prices(matrix)
            self.assertEqual([row.net(0), row.net(1)], [expected, expected])

    def test_table_release_does_not_overwrite_or_silently_accept_edits(self):
        with TemporaryDirectory() as folder:
            src = Path(folder)/"synthetic.json"
            src.write_bytes(self.raw)
            out = Path(folder)/"out"
            argv = [str(src), "--synthetic", "--tables-only"]
            main(argv+["--write-new", str(out)])
            self.assertEqual([p.name for p in out.iterdir()], ["TABLES.zh-CN.md"])
            main(argv+["--check", str(out)])
            with self.assertRaises(FileExistsError):
                main(argv+["--write-new", str(out)])
            (out/"TABLES.zh-CN.md").write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                main(argv+["--check", str(out)])

    def test_graph_rejects_malformed_and_wrong_mode_before_rendering(self):
        with self.assertRaises(ValueError):
            artifacts(self.raw, synthetic=False)
        broken = deepcopy(self.packet)
        broken["data"]["summary"]["by_price"]["stable"]["private"] = 1
        with self.assertRaises(ValueError):
            render(broken, synthetic=True)

    @skipUnless(setup_graphics(), "Requires Matplotlib and a CJK font")
    def test_reproducible_png_with_maximum_opposing_switches(self):
        def extreme(i, price, arm, tag):
            if arm == "facts":
                return "reject"
            return "old" if (arm == "procedure") == (tag != "near") else "other"

        packet = generated(extreme)
        before = deepcopy(packet)
        out = artifacts(encode(packet["data"], synthetic=True), synthetic=True)
        self.assertEqual(packet, before)
        self.assertIn("合成测试", out["TABLES.zh-CN.md"].decode())
        self.assertTrue(out["CHOICES.png"].startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(out["CHOICES.png"], render(packet, synthetic=True))
