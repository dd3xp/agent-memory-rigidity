from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest


FOLDER = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v50-distant-transfer"


class AnonymousTables(unittest.TestCase):
    def setUp(self):
        code = runpy.run_path(str(FOLDER/"check_tables.py"))
        self.check = code["reconcile"]
        self.data = code["read"](FOLDER)

    def test_aggregate_slopes(self):
        results = self.check(*self.data)
        self.assertEqual(set(results), {"stable", "changed", "difference"})
        self.assertEqual(self.data[1]["histories"], 6)

    def test_feasibility_totals(self):
        diag = json.loads((FOLDER/"feasibility.json").read_bytes())
        table = self.data[0]
        self.assertEqual(sum(x["histories"]*2 for x in table), diag["submitted"])
        self.assertEqual(sum(x["histories"]*2 for x in table if x["solutions"] > 4),
                         diag["wider_than_four"])
        for d in diag["groups"]:
            cells = [x for x in table if (x["tariff"] == "changed") == d["changed"]]
            sent = sum(x[d["arm"]+"_submitted"] for x in cells)
            accepted = sum(x[d["arm"]+"_delivered"] for x in cells)
            self.assertEqual(accepted, d["delivered_core"]+d["delivered_added"])
            self.assertEqual(sent-accepted, d["not_three"]+d["triple_wrong_amount"]+
                             d["volume_never_valid"]+d["valid_only_at_wider_width"])

    def test_changed_counts_and_costs(self):
        for name in ["price_gap_sum", "old_procedure_only", "histories", "facts_regret"]:
            rows, rates, groups = deepcopy(self.data)
            rows[4][name] += 1
            with self.assertRaises(ValueError):
                self.check(rows, rates, groups)

    def test_release_order_and_coverage(self):
        rows, rates, groups = deepcopy(self.data)
        self.assertEqual(self.check(rows, rates, groups), self.check(rows[::-1], rates, groups))
        with self.assertRaises(ValueError):
            self.check(rows[:-1], rates, groups)
        with self.assertRaises(ValueError):
            self.check(rows, rates, dict(groups, by_width=groups["by_width"][:-1]))
        rates["difference"]["slope"]["mean"] += 0.125
        with self.assertRaises(ValueError):
            self.check(rows, rates, groups)
