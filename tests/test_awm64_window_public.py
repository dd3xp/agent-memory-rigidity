"""Only synthetic answers. No private schedule, memories or checkpoints are needed."""

from copy import deepcopy
import json
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_window_effects import window_effects
from rigidity_benchmark.awm64_window_joint import joint_price_response
from rigidity_benchmark.awm64_window_public import public_summary, verify_summary
from tests.test_awm64_periods import artificial


def split(rows):
    return [(rows[:7], rows[7]["slot"]), (rows[8:10], rows[10]["slot"]), (rows[11:], None)]


def toy():
    groups, histories, rows = artificial("b")
    # Use two different histories for the 16-stable and 2-changed gaps.
    for g, arms in ((groups[1], ("facts", "procedure", "awm_rule", "awm_lm")),
                    (groups[2], ("awm_rule", "awm_lm", "procedure", "facts"))):
        block = {s["arm"]: s for s in g["sequence"][:4]}
        g["sequence"][:4] = [block[k] for k in arms]
    index = {r["slot"]: r for r in rows}
    rows = [index[item["slot"]] for _, item in schedule(groups)]
    return groups, histories, split(rows)


def inputs(data):
    effects = window_effects(*data)
    joint = joint_price_response(*data, effects)
    return effects, joint


class WindowRelease(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = inputs(toy())
        cls.public = public_summary(*cls.source)

    def test_fixed_support_and_missing_opening_endpoint(self):
        data = json.loads(json.dumps(self.public))
        verify_summary(data)
        self.assertEqual((data["observed"], data["unknown"]), (1022, 2))
        self.assertFalse(data["complete_panel"])
        self.assertEqual(data["joint"]["complete"], 94)
        for m, row in data["methods"].items():
            n = 95 if m == "procedure" else 96
            self.assertEqual(row["changed_multi"]["n"], n)
            self.assertEqual(row["changed_multi"]["excess"], 12*n)
            self.assertEqual(row["transitions"]["total"], 96 if m == "awm_rule" else 95)
            self.assertEqual(row["registered_net"], None if n == 95 else 96)
            self.assertEqual(row["net_bounds"], [n, 96])
            self.assertEqual(row["wide_minus_two_counts"], [0, 0, n-64, 0, 0])
            self.assertEqual(row["wide_minus_two_bounds"], [0, 96-n])
            self.assertEqual(row["decomposition"]["stable_matched_bill"], 12*row["transitions"]["total"])
        self.assertEqual(data["methods"]["awm_lm"]["decomposition"]["stable_unconfirmed_bill"], 12)

    def test_different_gap_placement_with_identical_headline_coverage(self):
        groups, histories, windows = toy()
        # Move the entire 2-changed block to 8-changed for the affected writer.
        seq = groups[2]["sequence"]
        for arm in ("facts", "procedure", "awm_lm", "awm_rule"):
            a, b = [next(i for i, s in enumerate(seq) if s["width"] == w
                         and s["arm"] == arm and s["changed"]) for w in (2, 8)]
            seq[a], seq[b] = seq[b], seq[a]
        by_slot = {r["slot"]: r for answers, _ in windows for r in answers}
        rows = []
        for i, (g, item) in enumerate(schedule(groups)):
            if i in (7, 10):
                rows.append(dict(slot=item["slot"]))
            elif item["slot"] in by_slot:
                rows.append(by_slot[item["slot"]])
            else:
                job = design.task(g, item=item)
                action = execute_plan(job, design.display(design.A, g["names"]), "submitted")
                rows.append(dict(slot=item["slot"], owner=g["owner"], result=action))
        a, b = inputs((groups, histories, split(rows)))
        self.assertEqual(a["scopes"]["assigned"]["procedure"]["pairs"], 95)
        self.assertEqual(a["scopes"]["assigned"]["procedure"]["exploratory_wide_minus_two"]["histories"], 32)
        with self.assertRaises(ValueError):
            public_summary(a, b)

    def test_missing_low_endpoint_reverses_the_order_of_the_bounds(self):
        data = toy()
        index = {r["slot"]: r for answers, _ in data[2] for r in answers}
        for g, item in schedule(data[0]):
            if item["changed"] and item["slot"] in index and item["width"] != 1:
                bits = design.display(design.A if item["arm"] == "facts" else design.B, g["names"])
                index[item["slot"]]["result"] = execute_plan(design.task(g, item=item), bits, "submitted")
        row = public_summary(*inputs(data))["methods"]["procedure"]
        self.assertEqual(row["net_bounds"], [-96, -95])
        self.assertEqual(row["wide_minus_two_bounds"], [-1, 0])
        self.assertEqual(row["decomposition"]["away_from_old"]["stable_agreement"], 95)
        self.assertEqual(row["decomposition"]["stable_matched_bill"], -1140)

    def test_no_detail_passes_through(self):
        effects, joint = deepcopy(self.source)
        for node in (effects, joint, effects["scopes"]["assigned"]["procedure"]["by_period"]["1"],
                     joint["assigned"]["pooled"]["patterns"],
                     joint["assigned"]["pooled"]["sole_old"]["procedure"],
                     effects["scopes"]["assigned"]["awm_rule"]["contrast"]["totals"]["facts"]):
            node["private"] = {"note": "do not emit"}
        public = public_summary(json.loads(json.dumps(effects)), joint)
        self.assertEqual(public, self.public)
        self.assertFalse({"by_period", "within_period", "private", "v47_eligible"} &
                         set(json.dumps(public).split('"')))

    def test_public_recount_rejects_fields_numbers_and_derived_edits(self):
        for path, value in (
            (("extra",), "not allowed"),
            (("complete_panel",), True),
            (("methods", "procedure", "registered_net"), 95),
            (("methods", "procedure", "decomposition", "stable_matched_bill"), 0),
            (("methods", "procedure", "wide_minus_two_counts"), [0, 0, 32, 0, 0]),
            (("methods", "procedure", "wide_minus_two_bounds"), [0, 0]),
            (("methods", "procedure", "by_setting", "2-changed", "facts_old"), False),
            (("methods", "awm_rule", "by_setting", "1-stable", "to_old"), 1),
            (("methods", "awm_rule", "transitions", "benefit"), 3),
            (("methods", "awm_lm", "cross_period", "cross_pairs"), 0),
            (("joint", "sole_old", "awm_lm", "rate_extrema"), [[1, 0], [1, 0]]),
            (("joint", "sole_old", "awm_rule", "count"), [0, "private"]),
        ):
            x = deepcopy(self.public)
            dst = x
            for name in path[:-1]:
                dst = dst[name]
            dst[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                verify_summary(x)

    def test_private_partition_and_accounting_must_reconcile(self):
        for field in ("excess", "to_old", "stable", "period", "coverage", "pattern", "early"):
            a, b = deepcopy(self.source)
            row = a["scopes"]["assigned"]["procedure"]
            if field in ("excess", "to_old"):
                row["by_period"]["3"]["contrast"][field] -= 1
            elif field == "stable":
                row["by_period"]["cross"]["transitions"]["harm"] -= 1
            elif field == "period":
                a["support"]["period_counts"] = [7, 2, 1012]
            elif field == "coverage":
                a["support"]["bounds"]["versus_facts"]["procedure"]["coverage"]["2"]["changed_pairs"] = 32
            elif field == "pattern":
                b["assigned"]["by_width"]["2"]["patterns"]["111"] -= 1
            elif field == "early":
                a["support"]["bounds"]["unopened"] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                public_summary(a, b)

    def test_all_invalid_is_observed_not_unknown_or_an_eligible_case(self):
        data = toy()
        for rows, _ in data[2]:
            for r in rows:
                r["result"] = execute_plan({}, None, "invalid")
        result = public_summary(*inputs(data))
        row = result["methods"]["procedure"]
        self.assertEqual((row["changed_multi"]["facts_absent"], row["changed_multi"]["joint"]), (95, 0))
        self.assertEqual(result["joint"]["denominator_bounds"], [0, 0])
        self.assertIsNone(result["joint"]["sole_old"]["procedure"]["rate_extrema"])
        self.assertEqual(result["unknown"], 2)

    def test_more_old_choices_can_hide_the_opposite_stable_matched_direction(self):
        data = toy()
        index = {r["slot"]: r for answers, _ in data[2] for r in answers}
        for i, g in enumerate(data[0]):
            for item in g["sequence"]:
                if item["width"] == 1 or item["slot"] not in index:
                    continue
                job = design.task(g, item=item)
                arm = item["arm"]
                width = item["width"]
                changed = item["changed"]
                action = design.B if changed else design.A
                if width == 2 and changed and i in (12, 13) and arm == "facts":
                    action = design.A
                if width == 2 and changed and i in (14, 15, 16) and arm == "procedure":
                    action = design.A
                if width == 2 and not changed and i == 15 and arm == "procedure":
                    action = design.B
                bits = design.display(action, g["names"])
                if width == 2 and changed and i == 16 and arm == "facts":
                    bits = "0000000"
                if width == 8 and changed and i == 17:
                    if arm == "facts":
                        costs = design.feasible(job)
                        bits = next(k for k, price in costs.items() if 22 < price < 34)
                        rest = 34-costs[bits]
                    elif arm == "procedure":
                        bits = design.display(design.A, g["names"])
                index[item["slot"]]["result"] = execute_plan(job, bits, "submitted")
        row = public_summary(*inputs(data))["methods"]["procedure"]
        self.assertEqual(row["observed_net"], 2)
        self.assertEqual(row["net_bounds"], [2, 3])
        detail = row["decomposition"]
        self.assertEqual(set(detail["toward_old"].values()), {1})
        self.assertEqual(detail["away_from_old"]["stable_agreement"], 2)
        self.assertEqual(detail["stable_matched_bill"], -12)
        self.assertEqual(detail["stable_unconfirmed_bill"], 12)
        self.assertEqual(detail["remaining_joint_bill"], rest)
        self.assertEqual(row["changed_multi"]["excess"], rest)
        self.assertGreater(row["changed_multi"]["facts_failed_bill"], 0)
