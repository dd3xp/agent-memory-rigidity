"""Cross-check the post-study decision analysis without any new collection."""
from fractions import Fraction
import json
from pathlib import Path
from unittest import TestCase

from research.paper import policy_loss as p


class TestPolicyLoss(TestCase):
    @classmethod
    def setUpClass(cls):
        data = p.RESULTS / "release-v64-awm-main" / "main-aggregates.json"
        cls.cells, cls.panels = p.released_cells(json.loads(data.read_bytes()))
        cls.stats = p.calculate()

    def test_reproduce(self):
        self.assertEqual(self.stats, json.loads(Path(p.__file__).with_name("policy-loss.json").read_bytes()))
        for price, totals in self.panels.items():
            for method, loss in totals.items():
                for penalty in [0, 1]:
                    self.assertEqual(loss.at(penalty), sum(
                        row[method].at(penalty) for key, row in self.cells.items() if key.endswith(price)
                    ))

    def test_equal_width_crossings(self):
        self.assertEqual(self.stats["balanced_widths"]["changed"], [
            dict(penalty="0", at=["awm_rule"], until_next=["awm_rule"]),
            dict(penalty="6", at=["awm_lm", "awm_rule"], until_next=["awm_lm"]),
            dict(penalty="8", at=["awm_lm", "facts"], until_next=["facts"]),
            dict(penalty="98", at=["facts", "procedure"], until_next=["procedure"]),
        ])
        self.assertEqual(self.stats["balanced_widths"]["stable"], [
            dict(penalty="0", at=["facts", "procedure"], until_next=["facts"])
        ])

    def test_adversarial_mixture(self):
        for k in list(range(205)) + [10000]:
            x = Fraction(k, 2)
            direct = {a: max(
                row[a].at(x) - min(loss.at(x) for loss in row.values())
                for row in self.cells.values()
            ) for a in p.ARMS}
            self.assertEqual(direct, {
                "facts": max(10 - x, 4, x - 58), "procedure": max(x, 72),
                "awm_rule": max(16 + x, 2 * x - 68), "awm_lm": max(8 + x, 2 * x - 68),
            })
            for a, value in direct.items():
                terms = self.stats["worst_regret_max_of"][a]
                self.assertEqual(max(p.Loss(**t).at(x) for t in terms), value)
        self.assertEqual(self.stats["least_worst_regret"], [
            dict(penalty="0", at=["awm_lm"], until_next=["awm_lm"]),
            dict(penalty="1", at=["awm_lm", "facts"], until_next=["facts"]),
        ])

    def test_mixture_certificate(self):
        for x in range(10, 59):
            self.assertEqual(p.certificate(self.cells, x), {
                "rule_probability": str(Fraction(4, 20 + x)),
                "worst_gap": str(Fraction(4 * (16 + x), 20 + x)),
            })
        for x in (9, 59):
            with self.assertRaises(ValueError):
                p.certificate(self.cells, x)

    def test_missing_cell_is_not_zero(self):
        source = p.RESULTS / "release-v64-awm-main" / "main-aggregates.json"
        data = json.loads(source.read_bytes())
        m = data["models"]["gemini-3.5-flash-lite"]
        m["scientific"]["assigned"]["cells"]["8-stable"]["totals"]["facts"]["absent"] = 1
        with self.assertRaises(ValueError):
            p.released_cells(data)
