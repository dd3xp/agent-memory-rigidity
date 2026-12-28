"""Run on public task layouts and artificial history cards only."""

from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark import rollup_workflow_tag as control
from rigidity_benchmark.awm64_memory import rule_library, successful
from rigidity_benchmark.price44_request import ORDERS, execute_plan
from rigidity_benchmark.rollup_geometry import PLANS


def sample(group):
    bits = h.display(h.A, group["names"])
    jobs = [h.task(group, old=i) for i in range(2)]
    old = [execute_plan(job, bits, "submitted") for job in jobs]
    choices = dict(zip(h.NAMES, [ORDERS[int(b)] for b in bits], strict=True))
    demos = [dict(accepted=True, choices=choices, job=job, cost=22) for job in jobs]
    return dict(owner=group["owner"], old=old, notes=dict(
        facts=None, procedure="Synthetic example, leave workflow_index 0 unchanged.",
        awm_rule=rule_library(successful(demos), 0)))


def body(raw):
    payload = json.loads(raw)
    return json.loads(payload["contents"][0]["parts"][0]["text"])


class CompetingWorkflows(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = control.replica()["schedule"]
        cls.covers = list(control.covers(control.edges(cls.groups)))
        cls.used = sorted({edge for matching in cls.covers for edge in matching})

    def test_no_writer_reuse_and_no_silent_drop(self):
        self.assertEqual(len(set(tuple(sorted(x)) for x in self.covers)), 120)
        self.assertEqual(len(self.covers), 120)
        self.assertEqual(len(self.used), 33)
        for matching in self.covers:
            self.assertEqual(sorted(i for pair in matching for i in pair), list(range(32)))
        self.assertEqual(list(control.covers([e for e in self.used if 0 not in e])), [])

    def test_price_endpoints_are_the_unchanged_old_actions(self):
        amounts = control.amount_pairs(self.groups)
        for i, j in self.used:
            pair = self.groups[i], self.groups[j]
            view = next(control.views(*pair))
            jobs = control.witness(*pair, next(amounts), view)
            plans = [h.display(h.A, g["names"]) for g in pair]
            for price, job in enumerate(jobs):
                accepted = {bits: x["cost"] for bits in PLANS
                            if (x := execute_plan(job, bits, "submitted"))["delivered"]}
                self.assertEqual(accepted, {plans[price]: 22, plans[1-price]: 34})
            for g in pair:
                self.assertTrue(all(y != z for y, z in zip(g["view"], view, strict=True)))
                actions = dict(zip(h.NAMES, h.display(h.A, g["names"]), strict=True))
                old_rows = [int(actions[key]) for key in g["view"]]
                by_row = dict(zip(view, old_rows, strict=True))
                for plan in plans:
                    self.assertEqual(sum(by_row[n] != int(b) for n, b in zip(h.NAMES, plan)), 4)

    def test_both_cards_are_visible_at_every_index(self):
        i, j = self.used[0]
        pair = self.groups[i], self.groups[j]
        originals = [sample(g) for g in pair]
        untouched = deepcopy(originals)
        jobs = control.witness(*pair, next(control.amount_pairs(self.groups)), next(control.views(*pair)))
        for material, job, reverse in product(control.MATERIALS, jobs, (False, True)):
            cards = [control.archive_card(g, hist, material)
                     for g, hist in zip(pair, originals, strict=True)]
            if reverse:
                cards.reverse()
            variants = control.tag_bodies(job, cards)
            self.assertEqual(len({len(x) for x in variants}), 1)
            self.assertEqual(sum(x != y for x, y in zip(variants[1], variants[2])), 1)
            masked = []
            for idx, wire in enumerate(variants):
                payload = body(wire)
                self.assertEqual(payload["job"], job)
                self.assertEqual(payload["archive"]["entries"], cards)
                self.assertEqual(payload["archive"].pop("workflow_index"), idx)
                masked.append(payload)
                for card in cards:
                    self.assertEqual("saved_experience" in card, material != "facts")
                    self.assertEqual(len(card["historical_facts"]), 2)
            self.assertEqual(masked, [masked[0]] * 3)
        self.assertEqual(untouched, originals)

    def test_bad_experience_or_reused_card_stops(self):
        i, j = self.used[0]
        g, other = self.groups[i], self.groups[j]
        hist = sample(g)
        card = control.archive_card(g, hist, "awm_rule")
        with self.assertRaises(ValueError):
            control.tag_bodies(h.task(g, old=0), [card, card])
        with self.assertRaises(ValueError):
            control.archive_card(other, hist, "procedure")
        hist["notes"]["awm_rule"] = sample(other)["notes"]["awm_rule"]
        with self.assertRaises(ValueError):
            control.archive_card(g, hist, "awm_rule")
        hist["old"][1]["cost"] += 1
        with self.assertRaises(ValueError):
            control.archive_card(g, hist, "facts")

    def test_same_bill_can_mask_opposite_responses_to_the_pointer(self):
        examples = control.controls()
        for key in ("follow", "first", "digit"):
            self.assertEqual(examples[key]["tagged_costly"], 64)
            self.assertEqual(examples[key]["excess"], 768)
        self.assertEqual([(examples[k]["toward"], examples[k]["against"])
                          for k in ("follow", "first", "digit")], [(64, 0), (0, 0), (32, 32)])
        self.assertEqual(examples["rescue"]["toward"], examples["follow"]["toward"])
        self.assertEqual(examples["rescue"]["excess"], -768)
        self.assertEqual(examples["rescue"]["rescue"], 64)
        self.assertEqual(examples["optimize"]["excess"], 0)

    def test_public_geometry_census(self):
        result = control.qualification()
        self.assertEqual((result["disjoint"], result["unrestricted_covers"]), (56, 1152))
        self.assertEqual((result["balanced"], result["balanced_covers"]), (49, 120))
        self.assertEqual((result["valid_views"], result["witness_jobs"]), ([25, 74], 66))
        self.assertEqual(result["model_calls"], 0)
