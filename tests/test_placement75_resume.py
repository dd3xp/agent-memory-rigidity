"""Synthetic recovery and independent-accounting checks. No service calls."""
import copy
import unittest

from research.check_placement75_partial import recount
from rigidity_benchmark import placement75_design as d
from rigidity_benchmark import placement75_resume as split
from rigidity_benchmark import placement75_trial as t
from test_placement75 import fixture


def interrupted(plan):
    histories, audit, rows = [], [], []
    for group in plan["groups"]:
        if group["owner"] != 70:
            # A separate missing note must remove exactly its own octet.
            histories.append(t.learn(group, d.MODEL, lambda r: fixture(r, "formal-0213"), audit))
            continue

        def second_missing(req):
            if req.slot == split.GAP:
                raise TimeoutError
            return fixture(req)

        try:
            t.learn(group, d.MODEL, second_missing, audit)
        except TimeoutError:
            first = t.learn(group, d.MODEL, fixture, [])["old"][0]
            histories.append(dict(owner=70, old=[first], missing_practice=split.GAP, writing="withheld"))
            attempt = dict(status="TimeoutError", usage=dict(input_tokens=None, output_tokens=None,
                                                              reasoning_tokens=None))
            audit.append(dict(slot=split.GAP, status="delivery_unknown", response_id=None,
                              reported_effort=None, model=d.MODEL, physical_attempts=[attempt]))
        else:
            raise AssertionError
    lock, work = split.freeze(plan, histories)
    for owner, cell, req in work:
        result = t.decide(fixture, req, audit)
        rows.append(dict(owner=owner, cell=cell, slot=req.slot, result=result))
    return lock, dict(rows=rows, histories=histories, audit=audit)


class ResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.candidate("c"*64, [], synthetic=True)
        cls.lock, cls.report = interrupted(cls.plan)
        cls.stats = split.summarize(cls.plan, cls.report)

    def test_only_independent_slots(self):
        prior, skip, allowed = split.partition(self.plan)
        self.assertEqual(len(allowed), 2598)
        self.assertEqual(skip, {"formal-0210"} | {r["slot"] for r in self.plan["groups"][69]["sequence"]})
        self.assertFalse(set(allowed) & (skip | prior | {"formal-0209"}))
        self.assertEqual(min(allowed), "formal-0211")
        self.assertEqual(len(self.lock["withheld"]), 16)
        self.assertEqual(len(self.report["rows"]), 2032)

    def test_charged_even_when_missing(self):
        stats = self.stats
        self.assertEqual(stats["usage"]["practice"]["attempts"], 512)
        self.assertEqual(stats["usage"]["write"]["attempts"], 255)
        self.assertEqual(stats["coverage"]["successful_practices"], 511)
        self.assertEqual(stats["primary"]["missing"], 2)
        self.assertEqual(stats["primary"]["bounds"], [-4 / 256, 4 / 256])
        self.assertTrue(recount(self.plan, self.report, stats, synthetic=True)["verified"])

    def test_no_reclassification_or_hidden_duplicates(self):
        audit = self.report["audit"]
        for substitute in (audit[:208] + audit[209:], audit + [audit[208]],
                           audit[:208] + [dict(audit[208], response_id="invented")] + audit[209:]):
            with self.assertRaises(ValueError):
                recount(self.plan, dict(self.report, audit=substitute), self.stats, synthetic=True)
        changed = copy.deepcopy(self.stats)
        changed["usage"]["practice"]["input_tokens_unreported"] -= 1
        self.assertRaises(ValueError, recount, self.plan, self.report, changed, synthetic=True)
