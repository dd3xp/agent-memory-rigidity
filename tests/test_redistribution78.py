"""The practice ablation must leave the underlying decisions intact."""
from copy import deepcopy
import unittest

from research.build_reuse import canonical
from research.check_redistribution78 import audit, unchanged_rows
from research.feasibility77_confirmation import formal_exclusions
from research.feasibility77_holdout import signatures
from research.feasibility77_replay import feasible
from research.redistribution78_cohort import exclusions, select, proof
from research.redistribution78_validate import validate
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark import feasibility77_request as task
from rigidity_benchmark import redistribution78_design as design


class PracticePrices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = {d: design.candidate(d, design.FIXTURE_SEED, i)
                        for d, i in (("route", 2), ("schedule", 1))}

    def test_exact_recovery_and_immutable_tests(self):
        for d, (original, panel) in self.examples.items():
            with self.subTest(domain=d):
                base, c = audit(d, panel, original)
                self.assertEqual(canonical(original), canonical(base))
                self.assertEqual(design.redistribute(d, original, design.FIXTURE_SEED,
                                                     2 if d == "route" else 1), panel)
                self.assertIsNot(panel["tests"][0][1], original["tests"][0][1])
                self.assertEqual(c["submissions"], (81 if d == "route" else 120)*6)
                self.assertEqual((c["tests"], c["fastest_optimal"], c["old_optimal"]), (4, 2, 2))
                self.assertEqual(c["complete_practice_plans"] - c["precedence_violations"], 16)
                self.assertEqual(c["cheapest_without_deadline_fails"], 4)
                self.assertEqual(c["cheap_precedence_violations"], 4 if d == "schedule" else 0)

    def test_price_equality_no_longer_identifies_old(self):
        for d, (original, panel) in self.examples.items():
            self.assertEqual(unchanged_rows(d, original["practice"])["price"], 1)
            self.assertEqual(unchanged_rows(d, panel["practice"]),
                             {"price": 0, "minutes": 0, "both": 0})
            self.assertRaises(ValueError, audit, d, original)

    def test_changed_header_job_or_practice_rejected(self):
        for d, (original, panel) in self.examples.items():
            for mode in ("header", "row", "practice-copy", "unbalanced", "test"):
                p = deepcopy(panel)
                field = design.base.FIELDS[d]
                job = p["practice"][0]
                if mode == "header":
                    job["limit"] += 1
                elif mode == "row":
                    job[field][0][2] += 1
                elif mode == "practice-copy":
                    p["practice"][1] = deepcopy(job)
                elif mode == "unbalanced":
                    for row in job[field]:
                        row[3] -= 1
                else:
                    p["tests"][0].reverse()
                    p["tests"][1].reverse()
                with self.subTest(domain=d, mode=mode), self.assertRaises(ValueError):
                    audit(d, p, original)

    def test_both_arms_see_the_same_two_jobs_without_order_keys(self):
        for d, (_, panel) in self.examples.items():
            episodes = []
            for job in panel["practice"]:
                old, = feasible(d, job)
                receipt = task.execute(d, job, dict(order=list(old)), "completed")
                episodes.append(pairs.episode(job, receipt))
            for row in panel["tests"]:
                for job in row:
                    pair = pairs.paired(d, job, episodes, "Check the time and compare all fees.",
                                        dict(facts="formal-0193", self="formal-0194"))
                    facts = pair["facts"].content
                    written = deepcopy(pair["self"].content)
                    self.assertTrue(written.pop("saved_experience"))
                    self.assertEqual(facts, written)
                    records = facts["historical_facts"]
                    self.assertEqual([v["job"] for v in records], panel["practice"])
                    self.assertTrue(all(set(r) == {"job", "accepted", "cost", "totals"}
                                        for r in records))

    def test_bounds_and_repeated_prices_recorded_in_order(self):
        original, first = self.examples["route"]
        prior = signatures("route", first)
        batch = select("route", design.FIXTURE_SEED, 1, prior)
        self.assertEqual(batch["rejections"][:2], [dict(candidate=1, reason="bounds"),
                                                   dict(candidate=2, reason="overlap")])
        self.assertEqual(batch["sample"][0]["candidate"], 4)
        self.assertTrue(prior.isdisjoint(batch["new_signatures"]))
        self.assertTrue(signatures("route", original) <= prior | set(batch["new_signatures"]))

    def test_offline_exclusions_are_additive(self):
        for d, (original, panel) in self.examples.items():
            blocked = exclusions(d)
            before = formal_exclusions(d)
            self.assertTrue(before < blocked)
            keys = signatures(d, original) | signatures(d, panel)
            self.assertEqual(len(keys), 6)
            self.assertTrue(keys <= blocked - before)

    def test_repeated_panel_and_wrong_commitment_rejected(self):
        batch = select("route", design.FIXTURE_SEED, 1, set())
        h = batch["sample"][0]
        h["sequence"] = []
        batch["sample"] = [dict(h, candidate=i, owner=i-1) for i in range(2, 66)]
        with self.assertRaisesRegex(ValueError, "repeated tariff"):
            validate(batch, proof(batch))
        sealed = proof(batch)
        batch["sample"][0]["family"]["tests"][1].reverse()
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            validate(batch, sealed)
