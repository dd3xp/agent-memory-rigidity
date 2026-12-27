from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import pick52_design as d
from rigidity_benchmark import pick52_pairs as pairs
from rigidity_benchmark import pick52_trial as trial


class PairTests(unittest.TestCase):
    def setUp(self):
        self.small = {"old": {"old": 1}, "local": {"old": 0}}
        self.big = dict(self.small, added={"old": 0})
        self.tables = self.small, self.big

    def test_fixed_pair_relabels_a_miss(self):
        rows = pairs.order_totals([([("old", "added")]*2, self.tables)])
        self.assertEqual((1, 1), (rows["old_gap_start"], rows["old_gap_end"]))
        gain = rows["events"]["procedure_vs_other"]
        self.assertEqual(1, gain["change"])
        self.assertEqual(dict(min=1, max=1, sum_six=6), gain["terms"]["eligibility"])
        self.assertEqual(-1, rows["events"]["procedure_vs_miss"]["change"])

    def test_narrow_copying_with_different_counterpart(self):
        x = [("old", None), ("old", "local")]
        gain = pairs.order_totals([(x, self.tables)])["events"]["procedure_vs_other"]
        self.assertEqual(dict(min=1, max=1, sum_six=6), gain["terms"]["facts_choice"])
        self.assertEqual(0, gain["terms"]["procedure_choice"]["sum_six"])

    def test_all_three_interact(self):
        x = [(None, None), ("old", "added")]
        gain = pairs.order_totals([(x, self.tables)])["events"]["procedure_vs_other"]
        self.assertEqual(1, gain["change"])
        for part in gain["terms"].values():
            self.assertEqual(dict(min=0, max=1, sum_six=2), part)

    def test_closed_enum_and_mirror(self):
        for a, b, c, e in product(("old", "local", "added", None), repeat=4):
            x = pairs.order_totals([([(a, b), (c, e)], self.tables)])
            y = pairs.order_totals([([(b, a), (e, c)], self.tables)])
            self.assertEqual(x["old_gap_start"], int(a == "old")-int(b == "old"))
            self.assertEqual(x["old_gap_end"], int(c == "old")-int(e == "old"))
            self.assertEqual(y["old_gap_end"], -x["old_gap_end"])
            for k in ("other", "miss"):
                p, f = x["events"]["procedure_vs_"+k], y["events"]["facts_vs_"+k]
                self.assertEqual(p["change"], f["change"])
                self.assertEqual(p["terms"]["procedure_choice"], f["terms"]["facts_choice"])
                self.assertEqual(p["terms"]["eligibility"], f["terms"]["eligibility"])
            for r in x["events"].values():
                self.assertEqual(sum(t["sum_six"] for t in r["terms"].values()), 6*r["change"])

    def test_policy(self):
        rows = pairs.fixed_copy(d.build("1"*64))
        self.assertEqual([1, 1, 1, 1, 1, 26, 51, 76], [r["old_vs_cheaper"] for r in rows])
        self.assertTrue(all(r["old_vs_cheaper"]+r["old_vs_miss"] == r["old_gap"] == 125 for r in rows))

    def test_aggregate_agreement(self):
        plan = d.build("2"*64)
        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp)/"trial", plan, trial.scripted, [0]*60)
        rows = pairs.paired(plan, report)
        self.assertEqual(len(rows), 12)
        for r in rows:
            self.assertEqual((3, 3) if r["changed"] else (0, 0), (r["old_gap_start"], r["old_gap_end"]))
            self.assertEqual(0, sum(abs(a["change"]) for a in r["events"].values()))
