"""Blind, synthetic checks of the v67 release path. No collected responses."""

from copy import deepcopy
from itertools import combinations_with_replacement
import json
from unittest import TestCase

from research.rollup_scope_review import _interaction, _worst, anonymous_counts, review
from rigidity_benchmark import openness47_design as layout
from rigidity_benchmark import rollup_scope_pairs as scores
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan


class AnonymousReview(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.actions = {}
        for i, group in enumerate(replica()["schedule"]):
            for price, changed in scores.PRICES.items():
                task = layout.task(group, item=dict(width=2, changed=changed))
                for name, plan in (("old", layout.A), ("other", layout.B), ("bad", "0000000")):
                    bits = layout.display(plan, group["names"])
                    cls.actions[i, price, name] = execute_plan(task, bits, "submitted")
                cls.actions[i, price, "absent"] = execute_plan(task, None, "invalid")
                cls.actions[i, price, "unknown"] = None

    def fixture(self, policy):
        rows = []
        panels = {i: {} for i in range(32)}
        for i, panel in panels.items():
            for p, a, t in scores.CELLS:
                action = self.actions[i, p, policy(i, p, a, t)]
                panel[p, a, t] = action
                rows.append(dict(owner=i+1, cell=[p, t], arm=a, result=action, slot="never-publish"))
        return rows, scores.evaluate(panels)

    def test_joint_switches_are_separate_from_failures(self):
        def strategy(i, p, a, t):
            if a == "procedure" and t == "method":
                return (["old"]*9 + ["bad", "absent"] + ["other"]*21)[i]
            return "old" if i == 14 else "other"
        data = anonymous_counts(*self.fixture(strategy))
        self.assertNotIn("never-publish", json.dumps(data))
        checked = review(json.loads(json.dumps(data)))
        key = "procedure_method_minus_record"
        changed = checked["bills"]["changed"][key]
        self.assertEqual((changed["joint"], changed["more"], changed["less"], changed["net"]),
                         (30, 9, 1, 96))
        self.assertEqual(checked["bills"]["stable"][key]["net"], -96)
        self.assertEqual(checked["votes"]["changed"]["procedure"]["delivered_direction"], 1)
        self.assertTrue(checked["votes"]["changed"]["procedure"]["survives_missing"])
        self.assertIsNone(checked["votes"]["stable"]["procedure"]["delivered_direction"])

    def test_no_joint_deliveries_no_saving(self):
        def strategy(i, p, a, t):
            return "bad" if a == "procedure" and t == "record" else "old"
        data = anonymous_counts(*self.fixture(strategy))
        result = review(data)
        self.assertIsNone(result["bills"]["changed"]["procedure_method_minus_record"]["net"])
        self.assertGreater(data["summary"]["by_price"]["changed"]["arms"]["procedure"]
                           ["labels"]["record"]["rejected_cost"], 0)
        self.assertFalse(result["votes"]["changed"]["procedure"]["survives_missing"])

    def test_unknown_in_stable_turns_off_both_changed_tests(self):
        def strategy(i, p, a, t):
            if i == 0 and p == "stable" and a == "facts" and t == "neutral":
                return "unknown"
            return "old" if a != "facts" and t == "method" else "other"
        data = anonymous_counts(*self.fixture(strategy))
        for vote in review(data)["votes"]["changed"].values():
            self.assertEqual(vote["positive"], 32)
            self.assertIsNone(vote["delivered_direction"])
            self.assertFalse(vote["survives_missing"])

    def test_missing_decisions_can_remove_support(self):
        result = dict(four_delivered=31, counts={"-2": 0, "-1": 0, "0": 24, "1": 7, "2": 0},
                      old_count_bounds=[6, 7], total=7, sign_reference=2/128, adjusted=4/128,
                      worst_adjusted=36/256)
        vote = _interaction(result, [[0, 0, 24], [1, 1, 7], [-1, 0, 1]], True)
        self.assertEqual(vote["delivered_direction"], 1)
        self.assertFalse(vote["survives_missing"])

    def test_independent_bound_matches_sign_enumeration(self):
        limits = list(combinations_with_replacement(range(-2, 3), 2))
        for tail in combinations_with_replacement(limits, 3):
            for base in ([(1, 1)]*10, [(-1, -1)]*8, [(1, 1), (-1, -1)]):
                intervals = base + list(tail)
                self.assertEqual(_worst(intervals), min(1, 2*scores._worst_p(intervals)))

    def test_duplicate_or_altered_aggregates_rejected(self):
        rows, expected = self.fixture(lambda *args: "old")
        with self.assertRaises(ValueError):
            anonymous_counts(rows+[rows[0]], expected)
        with self.assertRaises(ValueError):
            anonymous_counts(rows, dict(expected, observed=0))
        data = anonymous_counts(rows, expected)
        for path in (("by_price", "changed", "procedure_minus_rule", "record", "left_extra_cost"),
                     ("by_price", "stable", "neutral_directions", "0", "0"),
                     ("by_price", "changed", "vs_facts", "procedure", "worst_adjusted"),
                     ("stable_by_changed", "awm_rule", "0", "0")):
            bad = deepcopy(data)
            field = bad["summary"]
            for key in path[:-1]:
                field = field[key]
            field[path[-1]] += 1
            with self.assertRaises(ValueError):
                review(bad)
