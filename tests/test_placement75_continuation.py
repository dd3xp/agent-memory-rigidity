"""Offline checks for two interrupted but non-overlapping practice segments."""
from copy import deepcopy
import unittest

from research.check_placement75_continuation import recount
from rigidity_benchmark import placement75_continuation as resume
from rigidity_benchmark import placement75_design as d
from test_placement75_resume import interrupted


class ContinuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.candidate("a"*64, [], synthetic=True)
        # This fixture also has an unrelated, known invalid note for history 71.
        _, report = interrupted(cls.plan)
        g = cls.plan["groups"][170]
        report["histories"][170] = dict(owner=171, old=[], missing_practice="formal-0511", writing="withheld")
        omitted = {c["slot"] for c in g["sequence"]} | {"formal-0512", "formal-0513"}
        report["rows"] = [r for r in report["rows"] if r["slot"] not in omitted]
        audit = [a for a in report["audit"] if a["slot"] not in omitted]
        loss = deepcopy(audit[208])
        loss.update(slot="formal-0511")
        loss["physical_attempts"][0]["status"] = "RemoteDisconnected"
        assert audit[509]["slot"] == loss["slot"]
        audit[509] = loss
        report["audit"] = audit
        cls.report = report
        cls.stats = resume.summarize(cls.plan, report)

    def test_neither_paid_nor_dependent_slots_admitted(self):
        middle, skipped, allowed = resume.partition(self.plan)
        held = {r["slot"] for i in (69, 170) for r in self.plan["groups"][i]["sequence"]}
        self.assertEqual(skipped, held | {"formal-0210", "formal-0512", "formal-0513"})
        self.assertEqual(middle, {f"formal-{i:04}" for i in range(211, 511)})
        self.assertEqual(min(allowed), "formal-0514")
        self.assertEqual(len(allowed), 2287)
        self.assertEqual(len(allowed) + resume.SPENT + 256, 3053)
        self.assertFalse(set(allowed) & (skipped | middle | set(resume.GAPS.values())))

    def test_missing_and_ineligible_are_separate(self):
        lock, work = resume.freeze(self.plan, self.report["histories"])
        self.assertEqual(len(lock["withheld"]), 24)
        self.assertEqual(len(work), 2024)
        self.assertEqual(self.stats["primary"]["bounds"], [-6/256, 6/256])
        self.assertEqual(self.stats["primary"]["missing"], 3)
        self.assertEqual(self.stats["coverage"]["successful_practices"], 509)
        self.assertEqual(self.stats["usage"]["practice"]["attempts"], 511)
        self.assertEqual(self.stats["usage"]["write"]["attempts"], 254)
        self.assertTrue(recount(self.plan, self.report, self.stats, synthetic=True)["verified"])

    def test_recount_rejects_fabricated_practice(self):
        hist = deepcopy(self.report["histories"])
        hist[170]["old"] = [hist[0]["old"][0]]
        report = dict(self.report, histories=hist)
        self.assertRaises(ValueError, recount, self.plan, report, self.stats, synthetic=True)
        self.assertRaises(ValueError, resume.summarize, self.plan, report)

    def test_recount_rejects_replaced_or_hidden_loss(self):
        audit = self.report["audit"]
        for key, value in (("status", "completed"), ("response_id", "guessed"), ("slot", "formal-0512")):
            changed = audit.copy()
            changed[509] = dict(changed[509], **{key: value})
            self.assertRaises(ValueError, recount, self.plan, dict(self.report, audit=changed),
                              self.stats, synthetic=True)
        change = deepcopy(audit[509])
        change["physical_attempts"][0]["usage"]["input_tokens"] = 0
        self.assertRaises(ValueError, recount, self.plan, dict(self.report, audit=audit[:509]+[change]+audit[510:]),
                          self.stats, synthetic=True)
