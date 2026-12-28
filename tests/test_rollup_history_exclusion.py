from copy import deepcopy
from itertools import combinations
import json
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark.rollup_cue_mirrors import CATEGORIES, STATES
from rigidity_benchmark.rollup_history_exclusion import floor_by_group, summarize


def matrix(rows):
    table = [[0]*len(STATES) for _ in STATES]
    for left, right in rows:
        table[STATES.index(left)][STATES.index(right)] += 1
    return dict(original_by_repriced=table)


def example():
    return {
        "letter_costly": [("higher", "higher"), ("same", "same"), ("lower", "same"), ("same", "higher")],
        "both_costly": [("same", "same"), ("higher", "higher"), ("higher", "same"), ("same", "higher")],
        "row_costly": [("same", "same")]*4,
        "neither_costly": [("nondelivery", "same"), ("same", "lower"), ("unknown", "higher"), ("same", "same")],
    }


class MarginalCheck(TestCase):
    def test_bound_holds_for_every_common_removal_and_may_be_loose(self):
        cases = example()
        amounts = {"higher": 12, "lower": -12, "same": 0}
        margins = {k: matrix(v) for k, v in cases.items()}
        for k in range(4):
            groups = floor_by_group(margins, 4, k)
            totals = []
            for keep in combinations(range(4), 4-k):
                total = sum(amounts[cell] for cat in CATEGORIES for i in keep
                            for cell in cases[cat][i] if cell in amounts)
                self.assertGreaterEqual(total, sum(groups.values()))
                totals.append(total)
            if k == 0:
                self.assertEqual(totals, [sum(groups.values())])
            if k == 1:
                self.assertGreater(min(totals), sum(groups.values()))

    def test_whole_history_exclusion_preserves_reverse_bills(self):
        margins = {key: matrix(x) for key, x in example().items()}
        costs = floor_by_group(margins, 4, 1)
        self.assertEqual(costs["letter_costly"], 0)
        self.assertEqual(costs["neither_costly"], -12)
        self.assertEqual(costs["both_costly"], 24)

    def test_incomplete_or_negative_margins_rejected(self):
        margins = {key: matrix(x) for key, x in example().items()}
        for k in (True, -1, 4):
            with self.assertRaises(ValueError):
                floor_by_group(margins, 4, k)
        with self.assertRaises(ValueError):
            floor_by_group(margins, 5, 1)
        margins["row_costly"]["original_by_repriced"][1][1] = -1
        with self.assertRaises(ValueError):
            floor_by_group(margins, 4, 1)


class PublishedHistoryCheck(TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        old = folder/"release-v64-awm-main"
        later = folder/"release-v65-rollup-relabel"
        cls.source = [json.loads(p.read_bytes()) for p in
                      (old/"main-aggregates.json", later/"summary.json", later/"retest.json")]

    def test_two_matched_public_releases(self):
        data = summarize(*self.source)
        self.assertEqual((data["histories"], data["dropped"], data["remaining"]), (32, 8, 24))
        self.assertEqual(data["all_width_anchors"], 4)
        self.assertEqual(data["repeated_anchors"], 5)
        self.assertEqual(data["repriced_strict_outside"], [3, 6])
        self.assertEqual(data["any_costly_outside_min"], 7)
        for arm, counts in data["controls"].items():
            self.assertEqual((counts["full_cost"], counts["drop_four"], counts["lower_cost"]), (348, 168, 72))
            self.assertEqual(counts["max_joint"], 192)
            self.assertEqual(list(counts["category_floors"].values()),
                             [36, 0, 48, -12] if arm == "facts" else [24, 0, 48, 0])
            self.assertEqual(counts["min_joint"], 190 if arm == "facts" else 188)
            self.assertEqual(counts["last_positive"], 10 if arm == "facts" else 11)

    def test_wrong_study_or_broken_link_rejected(self):
        first, second, third = deepcopy(self.source)
        first["synthetic"] = True
        with self.assertRaises(ValueError):
            summarize(first, second, third)
        third["choices"]["procedure"]["repriced"]["later"] -= 1
        with self.assertRaises(ValueError):
            summarize(self.source[0], second, third)
