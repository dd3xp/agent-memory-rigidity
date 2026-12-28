"""Known policies on synthetic decisions. No model calls."""

from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cues import CELLS, contrast, terms
from rigidity_benchmark.rollup_relabel import presentation, relabel


def fixture(group, rule):
    data = {}
    for change, n, p in CELLS:
        job = presentation(group, h.task(group, item=dict(width=2, changed=change)), n, p)
        names = relabel(group["names"]) if n else group["names"]
        role = h.B if rule(change, n, p) else h.A
        data[change, n, p] = execute_plan(job, h.display(role, names), "submitted")
    return data


class PriceCueTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = replica()["schedule"][0]
        cls.facts = fixture(cls.group, lambda change, n, p: change)

    def test_equal_costs_different_actions(self):
        for label, policy in (("name", lambda c, n, p: n), ("position", lambda c, n, p: p),
                              ("invariant", lambda c, n, p: False)):
            r = contrast(self.group, self.facts, fixture(self.group, policy))
            self.assertEqual((r["joint_delivery"], r["extra_bill"]), (8, 48))
            self.assertEqual({k: v for k, v in r["terms"].items() if v}, {label: 8, "price": -8})

    def test_fact_baseline_cancels_intrinsic_position_bias(self):
        rows = fixture(self.group, lambda c, n, p: p)
        self.assertEqual(set(contrast(self.group, rows, rows)["terms"].values()), {0})

    def test_interaction_is_separate(self):
        v = terms({(c, n, p): (-1)**(c+n+p) for c, n, p in CELLS})
        self.assertEqual({k: x for k, x in v.items() if x}, {"price_interaction": 8})

    def test_missing_does_not_become_an_action(self):
        memory = dict(self.facts)
        memory[CELLS[0]] = None
        r = contrast(self.group, self.facts, memory)
        self.assertEqual((r["memory"]["unknown"], r["memory"]["nondelivery"]), (1, 0))
        self.assertIsNone(r["terms"])
        memory[CELLS[0]] = execute_plan({}, None, "invalid")
        r = contrast(self.group, self.facts, memory)
        self.assertEqual((r["memory"]["unknown"], r["memory"]["nondelivery"]), (0, 1))
        self.assertIsNotNone(r["terms"])
        self.assertEqual((r["joint_delivery"], r["extra_bill"]), (7, 0))

    def test_missing_assignment_and_altered_bills_rejected(self):
        memory = dict(self.facts)
        memory[CELLS[1]] = dict(memory[CELLS[1]], cost=0)
        with self.assertRaises(ValueError):
            contrast(self.group, self.facts, memory)
        del memory[CELLS[1]]
        with self.assertRaises(ValueError):
            contrast(self.group, self.facts, memory)
