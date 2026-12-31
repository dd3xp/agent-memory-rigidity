"""Mutations of synthetic decisions only. No real histories or model access."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.check_placement75 import recount
from rigidity_benchmark import placement75_design as d, placement75_score as s, placement75_trial as t
from rigidity_benchmark.price44_trial import execute_plan
if __package__:
    from .test_placement75 import fixture
else:
    from test_placement75 import fixture


class PlacementRecount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.candidate("c"*64, [], synthetic=True)
        missing = cls.plan["groups"][-1]["writing"]["procedure"]
        with TemporaryDirectory() as temp:
            cls.report = t.run(Path(temp), cls.plan, lambda req: fixture(req, missing))

    def setUp(self):
        self.rows = {r["slot"]: deepcopy(r) for r in self.report["rows"]}
        self.current = dict(self.report, rows=list(self.rows.values()))

    def change(self, owner, arm, pos, target, price="changed"):
        g = self.plan["groups"][owner-1]
        slot, = [r["slot"] for r in g["sequence"] if r["cell"] == [price, arm, pos]]
        job = d.scene.task(g, item=dict(width=2, changed=price == "changed"))
        bits = d.scene.display(target, g["names"]) if target else None
        self.rows[slot]["result"] = execute_plan(job, bits, "submitted" if bits else "blocked")

    def check_outcome(self):
        value = s.score(self.plan, self.current)
        return recount(self.plan, self.current, value, synthetic=True)

    def test_denominator_and_missing_material(self):
        audit = self.check_outcome()
        self.assertFalse(audit["supported"])
        self.assertEqual((audit["complete"], audit["decisions"], audit["withheld"]), (255, 2040, 1))
        self.assertRaises(ValueError, recount, self.plan, self.current, s.score(self.plan, self.current))

    def test_facts_loss_can_make_interaction_look_better(self):
        for i in range(1, 32):
            self.change(i, "facts", "near", d.scene.A)
        audit = self.check_outcome()
        self.assertFalse(audit["supported"])
        self.assertNotIn("direction", audit["missed"])
        self.assertIn("facts_not_worse", audit["missed"])
        self.assertIn("self_gain", audit["missed"])

    def test_saving_requires_common_deliveries_and_stable_control(self):
        for i in range(1, 30):
            self.change(i, "procedure", "early", d.scene.A)
        self.change(1, "facts", "early", d.scene.A)
        self.change(2, "facts", "early", d.scene.A)
        self.assertTrue(self.check_outcome()["supported"])
        for i in range(40, 45):
            self.change(i, "procedure", "near", "0000000", "stable")
        self.change(47, "procedure", "near", None, "stable")
        self.assertIn("unchanged_prices", self.check_outcome()["missed"])

    def test_detect_paid_charges_ledger_and_duplicate(self):
        summary = s.score(self.plan, self.current)
        for patch in ("fee", "usage", "slot", "gate"):
            report, value = deepcopy(self.current), deepcopy(summary)
            if patch == "fee":
                report["rows"][0]["result"]["cost"] += 1
            elif patch == "slot":
                report["rows"][-1] = report["rows"][0]
            elif patch == "usage":
                value["usage"]["test"]["attempts"] += 1
            else:
                value["supported"] = True
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                recount(self.plan, report, value, synthetic=True)
