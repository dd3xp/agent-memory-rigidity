"""Synthetic effects and counterexamples. No provider requests or actual decision records."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.paper.exchange_counts import reconstruct
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.price46_aggregate import aggregate
from rigidity_benchmark.price46_design import STUDY, blocks, cheap, counterpart, feasible, prior, task
from rigidity_benchmark.price46_trial import execute, scripted, summarize


class GroupTests(TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]/"research/benchmark-results"/STUDY
        cls.plan = json.loads((base/"plan.json").read_bytes())
        cls.blocks = blocks()
        cls.owners = {g["owner"]: g for g in cls.plan["schedule"]}
        with TemporaryDirectory() as tmp:
            cls.report = execute(Path(tmp), cls.plan, scripted, workers=2)[0]
        cls.score = summarize(cls.plan, cls.report)
        cls.grouped = aggregate(cls.score)

    def with_off(self, policy):
        data = deepcopy(self.report)
        for r in data["rows"]:
            if r["arm"] == "off" and r["width"] > 1:
                g = self.owners[r["owner"]]
                b = self.blocks[r["owner"]-1]
                spec = task(b, g, item=r)
                method = policy(r)
                if method == "blocked":
                    raw = execute_plan(spec, None, "blocked")
                elif method == "invalid":
                    raw = execute_plan(spec, "0000000", "submitted")
                else:
                    low = cheap(g, r["changed"])
                    if method == "intermediate" and r["width"] > 2:
                        plan = next(k for k, v in feasible(spec).items() if 22 < v < 34)
                    else:
                        plan = prior(b, g, counterpart(low) if method == "costly" else low)
                    raw = execute_plan(spec, plan, "submitted")
                r["outcome"] = raw
        return reconstruct(aggregate(summarize(self.plan, data)))

    def test_counts_and_independent_tail(self):
        data = reconstruct(self.grouped)
        self.assertEqual("1/34359738368", data["test"]["two_sided"])
        self.assertTrue(data["test"]["positive"])
        self.assertEqual([36*34, 36*22, 36*22], data["primary"]["all_delivered_prices"])
        self.assertEqual(12, data["single"]["arms"]["infeasible_history"]["target"])
        self.assertEqual(12, data["single"]["comparisons"]["first_vs_off"]["lost"])
        self.assertEqual(0, data["single"]["all_delivered"])

    def test_same_primary_opposite_explanation(self):
        harm = reconstruct(self.grouped)["primary"]
        help_only = self.with_off(lambda row: "costly")["primary"]
        self.assertEqual(harm["sign_counts"], help_only["sign_counts"])
        self.assertEqual((36, 0), (harm["first_minus_off"], harm["off_minus_second"]))
        self.assertEqual((0, 36), (help_only["first_minus_off"], help_only["off_minus_second"]))

    def test_no_false_gains_from_failure(self):
        p = self.with_off(lambda row: "blocked" if row["width"] == 3 else "invalid")["primary"]
        self.assertEqual(0, p["all_delivered"])
        self.assertEqual(0, p["comparisons"]["first_vs_off"]["price_delta"])
        self.assertEqual(36, p["comparisons"]["first_vs_off"]["rescued"])
        self.assertEqual(24, p["arms"]["off"]["submitted"])
        self.assertEqual(0, p["arms"]["off"]["accepted_regret"])
        self.assertGreater(p["arms"]["off"]["charged"], 0)

    def test_middle_solutions_have_their_own_charge(self):
        p = self.with_off(lambda row: "intermediate")["primary"]
        self.assertEqual(24, p["arms"]["off"]["neither"])
        self.assertGreater(p["arms"]["off"]["accepted_regret"], 0)
        self.assertLess(p["arms"]["off"]["accepted_regret"], 24*12)

    def test_partial_does_not_pass_complete_checker(self):
        data = deepcopy(self.score)
        data["comparisons"].pop()
        with self.assertRaises(ValueError):
            aggregate(data)

    def test_no_writers_no_estimate(self):
        self.assertIsNone(reconstruct(aggregate(dict(comparisons=[], registered=None)))["test"])

    def test_anonymous_fields_only(self):
        text = json.dumps(self.grouped)
        for name in ("slot", "owner", "writer", "response_id", "content", "choices", "plan", "workflow"):
            self.assertNotIn('"'+name+'"', text)

    def test_notices_edited_counts(self):
        for edit in ("pair", "marginal", "fee", "crossover", "sign", "omit_one", "unique"):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                data = deepcopy(self.grouped)
                cell = data["cells"][2]
                if edit == "pair":
                    cell["comparisons"]["second_vs_off"]["lost"] += 1
                if edit == "marginal":
                    cell["arms"]["cheap_history"]["target"] += 1
                if edit == "fee":
                    cell["all_delivered"]["charged"][1] += 1
                if edit == "crossover":
                    data["crossover"]["3"]["22"]["history"]["persist"] -= 1
                if edit == "sign":
                    cell["sign_counts"].reverse()
                if edit == "omit_one":
                    data["block_summary"]["omit_one_range"] = [36, 36]
                if edit == "unique":
                    data["cells"][1] = deepcopy(cell)
                reconstruct(data)
