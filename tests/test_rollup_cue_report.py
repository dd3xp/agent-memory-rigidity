"""Counterexamples with synthetic materials. No model, network or saved experiment."""

from copy import deepcopy
import json
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_design import allocate, assignment
from rigidity_benchmark.rollup_cue_report import charges, render
from rigidity_benchmark.rollup_cue_retest import retest
from rigidity_benchmark.rollup_cue_retest_audit import audit_retest
from rigidity_benchmark.rollup_relabel import presentation
from tests.test_rollup_cue_public import ABSENT, release
from tests.test_rollup_cue_retest_audit import SEED, baseline, earlier
from tests.test_rollup_cues import fixture


KEY = "procedure_vs_facts"


def scenario(groups, policy):
    panels = {}
    for g in groups:
        i = g["owner"]

        def reference(p, n, r):
            # B is cheap after repricing. Only the first block changes anything.
            return p and not (i <= 8 and n)

        def procedure(p, n, r):
            if i > 8:
                return p
            if not p:
                return n and r
            return (n == r) if policy == "cost" else (n != r)

        ref = fixture(g, reference)
        panel = fixture(g, procedure)
        if policy == "tie":
            panel = ref
        if policy == "absent":
            panel = dict.fromkeys(panel, ABSENT)
        if policy == "refusal" and i == 5:
            job = presentation(g, design.task(g, item=dict(width=2, changed=True)), 1, 1)
            panel[True, 1, 1] = execute_plan(job, "0000000", "submitted")
        panels[i] = dict(facts=ref, procedure=panel, awm_rule=ref)
    rows = [dict(owner=i, arm=a, cell=list(c), slot=s, result=panels[i][a][c])
            for s, i, c, a in assignment(allocate(SEED))]
    summary = release(groups, panels)
    repeat = retest(groups, SEED, earlier(groups), rows)
    return summary, repeat, audit_retest(repeat, baseline(), summary)


def report(data):
    return render(*data, baseline(), synthetic=True)


class Report(TestCase):
    @classmethod
    def setUpClass(cls):
        groups = build("3"*64)["main35"]
        cls.cost = scenario(groups, "cost")
        cls.saving = scenario(groups, "saving")
        cls.absent = scenario(groups, "absent")
        cls.tie = scenario(groups, "tie")
        cls.refusal = scenario(groups, "refusal")

    def test_same_margins_gates_and_net_expense(self):
        a, b = self.cost[0], self.saving[0]
        self.assertEqual(a["science"]["arms"], b["science"]["arms"])
        self.assertEqual(a["matched_bills"], b["matched_bills"])
        for key in (KEY, "procedure_vs_awm_rule"):
            x, y = (s["science"]["differences"][key] for s in (a, b))
            self.assertEqual(x["tests"], y["tests"])
            for t in x["tests"].values():
                self.assertEqual((t["positive"], t["negative"], t["tied"]), (8, 0, 24))
                self.assertEqual(t["four_test_adjusted"], 0.03125)
            for summary, d in ((a, x), (b, y)):
                self.assertTrue(summary["science"]["name_screen_passed"])
                self.assertTrue(summary["science"]["joint_directions_positive"])
                self.assertEqual((d["higher"], d["lower"], d["bill_difference"]), (16, 8, 96))
                self.assertEqual(d["tests"]["name"]["average"], 0.1875)
                self.assertEqual(d["tests"]["name_minus_position"]["average"], 0.125)

    def test_different_price_interaction_and_cost_in_the_two_conflicts(self):
        labels = ("letter_costly", "row_costly", "both_costly", "neither_costly")
        for case, totals, interaction in ((self.cost, [96, 0, 96, -96], 16),
                                          (self.saving, [0, -96, 192, 0], -48)):
            s = case[0]
            data = charges(s, KEY)
            self.assertEqual([sum(m["difference"] for m in data[k].values()) for k in labels], totals)
            self.assertEqual(s["science"]["differences"][KEY]["terms"]["price_interaction"]
                             ["sum_numerators"], interaction)
            self.assertEqual(sum(totals) + 6*interaction, 2*sum(totals[:2]))
            self.assertEqual(totals[0]-totals[1], 3*32)

    def test_same_old_panel_different_actual_overlap(self):
        self.assertIn("严格损失前轮 5 份，本轮 0 份，两轮重合 0 份", report(self.cost))
        self.assertIn("严格损失前轮 5 份，本轮 8 份，两轮重合 5 份", report(self.saving))
        self.assertIn("| 仅字母指向贵解 | 改价 | 32 | 8 | 0 | 24 | 0 | 96 |", report(self.cost))
        self.assertIn("| 仅行号指向贵解 | 改价 | 32 | 0 | 8 | 24 | 0 | -96 |", report(self.saving))

    def test_zero_difference_is_not_missing(self):
        out = report(self.tie)
        self.assertIn("| 事实 | 字母 | 0 | 0 | 32 | 0 | — | 否 |", out)
        self.assertIn("| 原价 | 128 | 2816 | 2816 | 0 |", out)
        self.assertIn("共同交付时左方多付 0 次，少付 0 次，净差 0。", out)

    def test_one_sided_delivery_can_pass_the_screen_without_any_paired_bill(self):
        out = report(self.absent)
        self.assertIn("四项同时通过 是。", out)
        self.assertIn("均值为正 否。", out)
        self.assertIn("| 事实 | 字母 | 正 | 0 | 0 | 0 | 8 |", out)
        self.assertIn("| 原价 | 0 | — | — | — |", out)
        self.assertIsNone(charges(self.absent[0], KEY)["letter_costly"]["repriced"]["difference"])

    def test_paid_rejection_is_visible_but_not_a_joint_price(self):
        s = self.refusal[0]
        arm = s["science"]["arms"]["procedure"]["repriced"]
        fee = arm["nondelivery_cost"]
        self.assertGreater(fee, 0)
        self.assertIn(f"| 自写流程 | 改价 | 127 | 15 | 2974 | 1 | {fee} |", report(self.refusal))
        cell = charges(s, KEY)["neither_costly"]["repriced"]
        self.assertEqual((cell["joint"], cell["incomplete"], cell["difference"]), (31, 1, 0))

    def test_three_way_anonymous_tables_are_stable_and_explicitly_labelled(self):
        out = report(self.cost)
        self.assertIn("合成示例，非实测", out)
        self.assertEqual(out, report(json.loads(json.dumps(self.cost, sort_keys=True))))
        self.assertEqual(out.count("只改该因素的边"), 3)
        self.assertIn("AWM 规则示范 − 事实（仅描述）", out)
        self.assertNotIn("合成示例", render(*self.cost, baseline(), synthetic=False))
        with self.assertRaises(ValueError):
            render(*self.cost, baseline(), synthetic=1)

    def test_lost_or_unapproved_fields_are_rejected(self):
        for i in range(3):
            data = deepcopy(self.cost)
            data[i]["free_text"] = "must not pass"
            with self.assertRaises(ValueError):
                report(data)
        data = deepcopy(self.cost)
        data[0]["unknown"] = 1
        with self.assertRaises(ValueError):
            report(data)

    def test_mismatched_price_or_sign_is_rejected(self):
        s = deepcopy(self.cost[0])
        s["matched_bills"][KEY]["original"]["focus"] -= 12
        with self.assertRaises(ValueError):
            charges(s, KEY)
        s = deepcopy(self.cost[0])
        s["delivery_split"][KEY]["numerators"]["name"]["both_delivered"] *= -1
        with self.assertRaises(ValueError):
            charges(s, KEY)

    def test_unrelated_transitions_and_booleans_are_rejected(self):
        with self.assertRaises(ValueError):
            report((*self.cost[:2], self.saving[2]))
        data = deepcopy(self.cost)
        data[2][KEY]["repeated"] = False
        with self.assertRaises(ValueError):
            report(data)
