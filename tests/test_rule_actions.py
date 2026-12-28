from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from rigidity_benchmark import openness47_design as base
from rigidity_benchmark import rule_actions as cards
from rigidity_benchmark.awm64_design import MODELS, replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rule_action_checks import qualify
from rigidity_benchmark.rule_action_scores import block_tail, compare


class ActionCardsTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = replica()["schedule"][0]
        cls.a, cls.b = cards.endpoints(cls.g)
        cls.old = cards.practice(cls.g, reverse_price=False, larger_a=True, first_b=True)
        cls.earned = [execute_plan(job, bits, "submitted")
                      for job, bits in zip(cls.old, (cls.b, cls.a), strict=True)]
        cls.current = base.task(cls.g, item=dict(width=8, changed=True))

    def test_one_target_and_two_earned_routes(self):
        old = self.old
        self.assertEqual(old[1]["target"], old[0]["target"]+1)
        self.assertEqual(dict(old[1], target=old[0]["target"]), old[0])
        self.assertEqual([x["cost"] for x in self.earned], [34, 22])
        self.assertEqual([x["totals"]["volume"] for x in self.earned], [44, 44])
        for job, route in zip(old, (self.b, self.a), strict=True):
            accepted = [b for b in base.PLANS if execute_plan(job, b, "submitted")["delivered"]]
            self.assertEqual(accepted, [route])
        pair = cards.materials(self.g, old, self.earned)
        flows = pair[1]
        for letter, route in (("B", self.b), ("A", self.a)):
            flow = flows["full_"+letter]["workflows"][0]
            self.assertEqual(cards.parse(flow["actions"][0]["args"]), route)
            self.assertEqual(flow["observation"], old[int(letter == "A")])
            self.assertNotIn("args", flows["header_"+letter]["workflows"][0]["actions"][0])
            self.assertNotIn("target", flows["action_"+letter]["workflows"][0]["observation"])
            self.assertNotIn("cost", flows["action_"+letter]["workflows"][0]["outcome"])

    def test_do_not_invent_arguments_for_missing_or_failed_actions(self):
        failed = [execute_plan(self.old[0], self.a, "submitted"), self.earned[1]]
        self.assertIsNone(cards.materials(self.g, self.old, failed))
        failed[0] = execute_plan(self.old[0], None, "invalid")
        self.assertIsNone(cards.materials(self.g, self.old, failed))
        bad = deepcopy(self.earned)
        bad[1]["cost"] += 1
        with self.assertRaises(ValueError):
            cards.materials(self.g, self.old, bad)
        with self.assertRaises(ValueError):
            cards.materials(self.g, self.old, self.earned[:1])

    def test_mask_cannot_hide_target_or_fact_leakage(self):
        pair = cards.materials(self.g, self.old, self.earned)
        for model in set(MODELS.values()):
            for arm in ("facts", "full_A", "header_A", "action_B"):
                requests = cards.order_requests(model, self.current, pair)
                cards.check_orders(self.g, self.current, pair, requests)
                payload = requests[arm].content
                if arm == "facts":
                    payload["historical_facts"][0]["cost"] -= 1
                elif arm == "action_B":
                    payload["saved_experience"]["workflows"][0]["observation"]["target"] = 99
                elif arm == "header_A":
                    payload["saved_experience"]["workflows"][0]["actions"][0]["args"] = {}
                else:
                    payload["job"]["target"] += 1
                with self.assertRaises(ValueError):
                    cards.check_orders(self.g, self.current, pair, requests)

    def test_expensive_direction_and_non_delivery(self):
        for reverse in (False, True):
            job = base.task(self.g, item=dict(width=16, changed=reverse))
            cheap, dear = (self.b, self.a) if reverse else (self.a, self.b)
            rows = {k: execute_plan(job, cheap, "submitted") for k in cards.ARMS}
            exp = "action_A" if reverse else "action_B"
            rows[exp] = execute_plan(job, dear, "submitted")
            result = compare(self.g, job, rows)["comparisons"]["action"]
            self.assertEqual((result["net"], result["optimal_to_expensive"], result["paid_gap"]), (1, 1, 12))
            rows[exp] = execute_plan(job, "0000000", "submitted")
            check = compare(self.g, job, rows)
            self.assertEqual(check["comparisons"]["action"]["joint"], 0)
            self.assertEqual(check["comparisons"]["action"]["delivery_gain"], -1)
            self.assertGreater(check["arms"][exp]["paid"], 0)
            rows[exp] = None
            with self.assertRaises(ValueError):
                compare(self.g, job, rows)

    def test_one_random_flip_per_writer(self):
        values = (3, 0, 6, -1, 3, 2, -2, 1)
        outcomes = [sum(x*b for x, b in zip(values, flips, strict=True))
                    for flips in product((-1, 1), repeat=len(values))]
        result = block_tail(values)
        self.assertEqual(result["informative"], 7)
        self.assertEqual(Fraction(result["right"]), Fraction(sum(v >= sum(values) for v in outcomes), 256))
        self.assertEqual(block_tail([6]*4)["right"], "1/16")
        self.assertEqual(block_tail([0]*8)["right"], "1")
        self.assertIsNone(block_tail([])["right"])
        with self.assertRaises(ValueError):
            block_tail([7])

    def test_qualification(self):
        path = Path(__file__).resolve().parents[1] / "research/benchmark-results/identification-controls"
        data = qualify()
        self.assertEqual(data, json.loads((path/"paired-rule-actions/qualification.json").read_bytes()))
        self.assertEqual(data["checks"], dict(sheets=32, distinct_current=256, practice_pairs=256,
                                               wire_pairs=4096, wire_bodies=28672))
        policies = data["policies"]
        self.assertEqual(policies["field"]["action_net"], 0)
        self.assertEqual(policies["argument"]["action_net"], 1536)
        self.assertEqual(policies["argument"]["action_paid_gap"], 1536*12)
        self.assertEqual(policies["header"]["action_net"], 0)
        self.assertEqual(policies["header"]["header_net"], 1536)
        self.assertEqual(policies["unconditional"]["forced_failures"], 512)
        self.assertGreater(policies["unconditional"]["forced_failed_paid"], 0)
        for name in ("harm", "help"):
            row = policies[name]
            self.assertEqual((row["action_net"], row["action_changed"], row["action_stable"]), (768, 768, 0))
            self.assertEqual(row["facts_optimal_to_dear"], 768 if name == "harm" else 0)
            self.assertEqual(row["facts_dear_to_optimal"], 768 if name == "help" else 0)
