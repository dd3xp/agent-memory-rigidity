"""Verify v47 cross-history warning values from counts and independent schedules."""
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import bill_transfer as study


class WarningTransferTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.calculate()
        cls.row = cls.report["scheduled"]

    def test_snapshot(self):
        snap = Path(study.__file__).with_name("bill-transfer.json")
        self.assertEqual(json.loads(snap.read_bytes()), self.report)
        self.assertEqual(self.report["accepted_old"], {"facts": 1, "procedure": 26})

    def test_counts_do_not_ignore_failure_or_unmatched_delivery(self):
        joint = study.load("recurrence.json")["spending"]["paid"]
        self.assertEqual(self.report["bills"]["facts"], joint["facts"] + 24)
        self.assertEqual(self.report["bills"]["procedure"], joint["procedure"] + 22)
        self.assertEqual(self.report["draft_edit_bills"], {"facts": 2122, "procedure": 2116})

    def test_reject_reverse_overlap_or_bad_margins(self):
        data = study.load("counts.json")
        cells = {c["width"]: c for c in data["cells"] if c["changed"] and c["width"] > 1}
        rec = study.load("recurrence.json")
        rec["net_old_count_by_writer"]["lower"] = 0
        with self.assertRaises(ValueError):
            study.margins(cells, rec)
        cells[8]["arms"]["facts"]["optimal"] -= 1
        with self.assertRaises(ValueError):
            study.margins(cells, study.load("recurrence.json"))

    def test_adverse_fees_from_even_premiums(self):
        # A single extra width-16 slot can cover neither, one of two higher
        # facts invoices totaling 8 extra, or a facts rejection instead.
        extras = {x for x in range(2, 12, 2) if 8-x in range(2, 12, 2)}
        changes = {(0, 0), (-2, 1)} | {(-x, 0) for x in extras}
        all_cases = {(16*12+gain+change, lost) for gain in (0, 4) for change, lost in changes}
        by_loss = {str(k): sorted(s for s, n in all_cases if n == k) for k in (0, 1)}
        self.assertEqual(self.row["fee_savings_by_lost_delivery_count"], by_loss)
        self.assertEqual(self.row["savings_vs_self"], [170, 196])
        self.assertEqual(self.row["extra_loss_vs_facts"], [78, 104])

    def test_all_three_nonconstant_classes(self):
        raw = study.load("plan.json")
        order = Counter(tuple(x["width"] for x in g["sequence"][1::2]
                              if x["changed"] and x["width"] > 1) for g in raw["schedule"])
        n, spared, random = set(), set(), set()
        # Seven histories have three warnings each, two have two and one has one.
        for a, b, c in product(order, repeat=3):
            if not Counter((a, b, c)) <= order:
                continue
            warnings = [[w != 8 for w in a], [w != 8 for w in b], [w == 2 for w in c]]
            suffixes = [2]*7 + [2-row.index(True) for row in warnings]
            n.add(sum(suffixes))
            spared.add(7*2 + sum(sum(row[row.index(True)+1:]) for row in warnings))
            gross = 0
            for j in (1, 2):
                h = 7 + sum(row[j] for row in warnings)
                gross += h*sum(s >= 3-j for s in suffixes)
            random.add(Fraction(gross, 32))
        self.assertEqual(spared, {16})
        self.assertEqual(self.row["actions"], [min(n), max(n)])
        self.assertEqual(self.row["matched_random_expected_hits"],
                         [str(min(random)), str(max(random))])
        self.assertEqual(self.report["two_first"]["matched_random_expected_hits"], ["5", "5"])
