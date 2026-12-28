"""Public released counts and deterministic tasks, without any run folders."""

from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.rollup_shared_facts import (
    PUBLIC, WIDTHS, bounds, check_roster, intersection_floor, published,
)


class MatchedPractice(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = tuple(json.loads((PUBLIC / name).read_bytes()) for name in (
            "main-aggregates.json", "three-window-aggregates.json",
            "three-window-tables.json", "width-overlap.json"))
        cls.result = published()

    def test_worst_case_placement_by_exhaustion(self):
        for n in range(1, 6):
            minimum = {}
            for sets in product(range(1 << n), repeat=3):
                sizes = tuple(x.bit_count() for x in sets)
                common = (sets[0] & sets[1] & sets[2]).bit_count()
                minimum[sizes] = min(minimum.get(sizes, n), common)
            for sizes, exact in minimum.items():
                self.assertEqual(intersection_floor(n, *sizes), exact)

    def test_no_negative_oversized_or_boolean_counts(self):
        for n in (-1, 33, False, 0.5):
            with self.assertRaises(ValueError):
                intersection_floor(32, 29, 31, n)
        with self.assertRaises(ValueError):
            intersection_floor(32)

    def test_same_jobs_and_successful_feedback_with_different_allocation(self):
        plan = build("6"*64)
        plan["main31"].reverse()
        check = check_roster(plan)
        self.assertEqual(check, self.result["design"])
        self.assertEqual(check["equal_fact_inputs_if_both_succeed"], 192)

    def test_wrong_sheet_pairing_fails(self):
        plan = build("6"*64)
        left, right = plan["main31"][:2]
        left["owner"], right["owner"] = right["owner"], left["owner"]
        with self.assertRaises(ValueError):
            check_roster(plan)

    def test_strict_and_weaker_requirements(self):
        r = self.result["counts"]
        self.assertEqual([r[k] for k in ("loss35", "same_practice", "procedure_best",
                                        "repriced_both_best", "both_prices_best")], [16, 13, 12, 10, 6])
        self.assertEqual(r["minimum_distinct_sheets"], 2)
        self.assertEqual(r["same_period_within31"], 4)
        self.assertEqual([r["widths"][w]["both_prices_best"] for w in WIDTHS], [2, 2, 2])
        self.assertEqual([r["widths"][w]["both_prices_best31_floor"] for w in WIDTHS], [30, 30, 29])

    def test_histories_have_their_own_denominator(self):
        r = self.result["counts"]
        self.assertEqual(r["comparable_practice_histories_floor"], 30)
        self.assertEqual(r["procedure_best_histories"], 5)
        self.assertEqual(r["procedure_best_all_three_histories"], 1)
        self.assertEqual(r["widths"]["2"]["available31"], 31)

    def test_sensitivity_to_the_count_reported_in_prose(self):
        for trained, expected in ((32, 9), (31, 6), (30, 3), (29, 0)):
            r = bounds(*self.inputs, trained31=trained)
            self.assertEqual(r["both_prices_best"], expected)

    def test_no_unmatched_trial_or_incomplete_practice_as_strict_witness(self):
        data = deepcopy(self.inputs)
        data[1]["methods"]["procedure"]["by_setting"]["2-changed"]["memory_optimal"] = 32
        with self.assertRaises(ValueError):
            bounds(*data, trained31=31)
        data = deepcopy(self.inputs)
        pool = data[0]["models"]["gemini-3.5-flash-lite"]["price_response"]
        pool["both_practices_and_all_memories"]["8"]["compared"]["procedure"]["harm"] -= 1
        with self.assertRaises(ValueError):
            bounds(*data, trained31=31)

    def test_inconsistent_four_way_tables_fail(self):
        data = deepcopy(self.inputs)
        data[1]["methods"]["procedure"]["transitions"]["both_adjust"] -= 1
        with self.assertRaises(ValueError):
            bounds(*data, trained31=31)
        data = deepcopy(self.inputs)
        data[2]["methods"]["procedure"]["widths"]["8"]["stable_best_delivered"] += 1
        with self.assertRaises(ValueError):
            bounds(*data, trained31=31)
