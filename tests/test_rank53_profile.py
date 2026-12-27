from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import rank53_design as d
from rigidity_benchmark import rank53_profile as p
from rigidity_benchmark import rank53_trial as trial


class ProfileTests(TestCase):
    def test_all_accepted_prices_on_both_displays(self):
        plan = d.build("53"*32)
        checked = 0
        for g in plan["schedule"]:
            for c, i in product((False, True), repeat=2):
                rows = d.quote_rows(g, c, False, d.CUES[i])
                for key, (delta, price) in d.base.evaluate(rows).items():
                    for limit in g["limits"][1:]:
                        if abs(delta) > limit:
                            continue
                        outside = min(key) >= 2
                        parts = p.terms(c, outside, key.count(0), price)
                        self.assertEqual(sum(parts), price-12)
                        checked += 1
        self.assertEqual(checked, 3*4*(10+60+110+160))

    def test_equal_price_can_hide_a_region_change(self):
        self.assertEqual(p.terms(True, False, 0, 18), (6, 0, 0))
        self.assertEqual(p.terms(True, True, 0, 18), (0, 0, 6))
        self.assertEqual(p.terms(True, False, 2, 22), (6, 4, 0))
        with self.assertRaises(ValueError):
            p.terms(True, True, 1, 12)
        with self.assertRaises(ValueError):
            p.terms(True, False, 1, 18)

    def test_miss_is_no_comparison(self):
        pair = {a: {"delivered": 0} for a in p.ARMS}
        row = p.group([(pair, dict.fromkeys(p.ARMS))])
        self.assertEqual(row["counts"]["facts"]["miss"], 1)
        self.assertIsNone(row["paid_gap"])
        self.assertIsNone(row["signed_parts"])

    def test_complete_locked_report(self):
        plan = d.build("1b"*32)
        with TemporaryDirectory() as root:
            report, _ = trial.execute(Path(root)/"suite", plan, trial.scripted, [1, 0]*30)
        summaries = p.review(plan, report)
        for summary in summaries:
            self.assertEqual(summary["n"], 12)
            self.assertEqual(summary["joint"], 12)
            bill = 72*int(summary["changed"])
            self.assertEqual(summary["counts"]["procedure"]["local_3"], 12)
            self.assertEqual(summary["signed_parts"], dict(region=bill, local_items=bill, remote_price=0))
            self.assertEqual(summary["paid_gap"], 2*bill)
