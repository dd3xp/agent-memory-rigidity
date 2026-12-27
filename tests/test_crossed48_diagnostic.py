from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import crossed48_design as design
from rigidity_benchmark import crossed48_trial as trial
from rigidity_benchmark.crossed48_aggregate import aggregate
from rigidity_benchmark.crossed48_diagnostic import diagnose, summarize_width
from tests.test_crossed48 import distinguish


def layout():
    obj = {}
    for width in (8, 16):
        for twin in (0, 1):
            selected = (int(width == 16), 1, 34 if width == 16 else 22)
            obj[True, width, twin] = dict(left=[selected]*2, right=[selected]*2, facts=[(0, 1, 22)])
    return obj


class ContrastCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("c"*64)
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"suite", cls.plan, distinguish, [i % 30 for i in range(80)])
        cls.counts = aggregate(cls.plan, cls.report)

    def test_shared_controls_and_losses(self):
        complete, partial = layout(), layout()
        partial[True, 16, 0]["facts"] = [(0, 0, 0)]
        partial[True, 8, 0]["left"][0] = (0, 0, 0)
        ledger, _ = summarize_width([complete, partial], True)
        self.assertEqual(ledger["old"]["numerator"], 16)
        self.assertEqual(ledger["old"]["omit_one_sum_range"], [8, 8])
        self.assertEqual(ledger["delivery"]["numerator"], 5)
        self.assertEqual(ledger["complete_block_work"]["denominator"], 8)
        self.assertEqual(ledger["complete_block_work"]["numerator"], 96)
        self.assertEqual(ledger["complete_block_work"]["blocks"], 1)

    def test_same_inputs_produce_no_estimate(self):
        with TemporaryDirectory() as tmp:
            sham, _ = trial.execute(Path(tmp)/"suite", self.plan, trial.scripted, [7]*80)
        check = diagnose(self.plan, sham, aggregate(self.plan, sham))
        self.assertIsNone(check["primary_support"])
        self.assertEqual(check["distinct_width_contrasts"]["stable"]["old"]["denominator"], 0)

    def test_independent_recount_and_no_placements(self):
        copy = deepcopy(self.report)
        copy["rows"].reverse()
        result = diagnose(self.plan, copy, self.counts)
        for key, value in self.counts["primary"].items():
            self.assertEqual(result["primary_support"][key], value)
        self.assertEqual(result["primary_support"]["statistic"], 80)
        self.assertEqual(result["distinct_width_contrasts"]["repriced"]["old"]["numerator"], 0)
        for private in ("history", "slot", "position", "owner", "allocation", "note", "arm"):
            self.assertNotIn(private, json.dumps(result))

    def test_incomplete_or_misbound(self):
        for error in ("duplicate", "missing", "changed", "anchor", "tail"):
            with self.subTest(error=error), self.assertRaises(ValueError):
                wrong = deepcopy(self.report)
                totals = deepcopy(self.counts)
                first = wrong["rows"][0]
                if error == "duplicate":
                    wrong["rows"].append(first)
                elif error == "missing":
                    wrong["rows"].pop()
                elif error == "changed":
                    first["changed"] = not first["changed"]
                elif error == "anchor":
                    wrong["histories"][0]["old"][0]["delivered"] = False
                else:
                    totals["primary"]["numerator"] += 1
                diagnose(self.plan, wrong, totals)
