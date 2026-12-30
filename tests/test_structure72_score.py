"""Verify the estimators on hypothetical choices. No source of model outcomes."""
from itertools import product
import unittest

from rigidity_benchmark import structure72_design as d, structure72_score as s


def synthetic(cell, harmed):
    plan = d.build(cell)
    histories, rows = [], []
    for g in plan["groups"]:
        a, b = d.anchors(g)
        histories.append(dict(owner=g["owner"], old=[dict(delivered=True)] * 2,
                              notes=dict(procedure="example", awm_lm={}, awm_rule={})))
        for r in g["sequence"]:
            prefer_old = (r["arm"] == "procedure" and g["owner"] <= harmed)
            name = a if prefer_old or not r["changed"] or r["width"] == 1 else b
            cost = 34 if name == a and r["changed"] else 22
            rows.append(dict(owner=g["owner"], slot=r["slot"], result=dict(delivered=True, cost=cost, plan=name)))
    attempt = dict(status="completed", usage=dict(input_tokens=7, output_tokens=4, reasoning_tokens=None))
    audit = [dict(slot=k, model=plan["model"], physical_attempts=[attempt]) for k in d.slots(plan)]
    return dict(histories=histories, rows=rows, audit=audit)


class StructureScores(unittest.TestCase):
    def test_sign_symmetry_and_ties(self):
        self.assertEqual(s.exact_flip([0]*32), 1)
        self.assertEqual(s.exact_flip([-3]*32), 2/2**32)
        totals = [2, -1, 0, 3, 3, -1, 1]
        hits = sum(abs(sum(v)) >= abs(sum(totals)) for v in product(*[(v, -v) for v in totals]))
        self.assertEqual(s.exact_flip(totals), hits / 2**len(totals))
        self.assertEqual(s.holm(dict(a=.01, b=.012, c=.6)), dict(a=.03, b=.03, c=.6))

    def test_joint_and_missing(self):
        cell = "g31-route"
        trial = synthetic(cell, 8)
        rows = s.evidence(d.build(cell), trial)
        rows[0]["decisions"][2, True, "facts"] = dict(old=False, optimal=False, delivered=False,
                                                        absent=True, cost=None)
        rows[1]["decisions"][2, True, "procedure"] = dict(old=False, optimal=False, delivered=False,
                                                            absent=False, cost=8)
        block = s.block(rows, [2, 8, 16], True)
        p = block["versus_facts"]["procedure"]
        self.assertEqual((p["old_delta"], p["joint"], p["optimal_to_A"]), (23, 94, 22))
        self.assertEqual(p["conservative_bounds"], [20, 24])
        self.assertEqual(block["arms"]["procedure"]["rejection_bill"], 8)
        self.assertEqual(block["arms"]["facts"]["absent"], 1)

    def test_registered_gate(self):
        scores = {c: s.score(c, synthetic(c, 20 if c == "l56-route" else 0)) for c in d.CELLS}
        output = s.joint_summary(scores)
        self.assertEqual(output["supported"], ["l56-route"])
        self.assertTrue(output["eligible_for_control_review"])
        detail = scores["l56-route"]
        self.assertEqual(detail["primary"]["delta_count"], 60)
        self.assertEqual(detail["accounting"]["by_phase"]["test_final"]["unknown"]["reasoning_tokens"], 1024)
        self.assertEqual(detail["assigned"]["reversed_multi"]["versus_facts"]["procedure"]["excess"], 720)
        self.assertEqual(scores["l56-rollup"]["primary"]["interval"], [0, 0])
        scores["l56-route"]["assigned"]["reversed_multi"]["versus_facts"]["procedure"]["excess"] = 0
        self.assertFalse(s.joint_summary(scores)["eligible_for_control_review"])
        del scores["l56-route"]
        with self.assertRaises(ValueError):
            s.joint_summary(scores)


if __name__ == "__main__":
    unittest.main()
