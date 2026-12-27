"""Offline public audit and synthetic action-level counterexamples for v47/v48."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

from rigidity_benchmark import openness47_design as wide, crossed48_design as crossed
from rigidity_benchmark.price44_request import execute_plan

HERE = (Path(__file__).resolve().parents[1] /
        "research/benchmark-results/identification-controls/bill-and-feasibility")
AUDIT = runpy.run_path(str(HERE / "audit.py"))
CONTROL = runpy.run_path(str(HERE / "controls.py"))
P, Q = CONTROL["ROUTES"]
practice = CONTROL["history"]
later = CONTROL["later"]
feedback = CONTROL["feedback"]
feasible = AUDIT["feasible"]
prices = AUDIT["prices"]
intersection = AUDIT["joint_candidates"]


class PublishedSchedules(unittest.TestCase):
    def test_inputs_and_strata(self):
        actual = AUDIT["results"]()
        self.assertEqual(actual, json.loads((HERE / "counts.json").read_bytes()))
        for name, n, widths, jobs in ((wide.STUDY, 32, (1, 2, 8, 16), 32),
                                      (crossed.STUDY, 10, (8, 16), 20)):
            panel = actual["studies"][name]
            self.assertEqual(panel["histories"], n)
            self.assertEqual(panel["practice_jobs"], n * 2)
            self.assertEqual(panel["cells"], 2 * len(widths) * jobs)
            self.assertEqual(len(panel["strata"]), 2 * len(widths))
            for row in panel["strata"]:
                w, rev = row["width"], row["tariff"] == "reversed"
                self.assertIn(w, widths)
                self.assertEqual(row["cells"], jobs)
                self.assertEqual(row["identifies_practice"], jobs)
                self.assertEqual(row["uniquely_cheapest"], jobs if w == 1 or not rev else 0)
                self.assertEqual(row["uniquely_most_expensive"], jobs if w == 1 or rev else 0)
                self.assertEqual(row["per_job"], dict(old_bill_candidates=10,
                                                      current_candidates=w, conditional_candidates=1,
                                                      regret=12 if rev and w > 1 else 0))

    def test_facts_envelope_holds_only_recorded_fields(self):
        for study in AUDIT["STUDIES"]:
            groups, _ = AUDIT["load_panel"](study)
            for g in groups:
                old = [wide.task(g, old=i) for i in (0, 1)]
                path, = feasible(old[0])
                # Hypothetical successes from the public plan, never a writer's raw records.
                receipts = [feedback(job, path) for job in old]
                for (_, changed, _), job in AUDIT["cells"](study, g).items():
                    payload = json.loads(CONTROL["exposure"](receipts, job))
                    text = payload["contents"][0]["parts"][0]["text"]
                    data = json.loads(text)
                    self.assertEqual(set(data), {"operation", "rules", "job", "historical_facts"})
                    self.assertEqual(data["job"], job)
                    self.assertEqual(data["historical_facts"], receipts)
                    for r in data["historical_facts"]:
                        self.assertEqual(set(r), {"job", "accepted", "cost", "totals"})
                        self.assertEqual(r["cost"], 22)
                        self.assertEqual(AUDIT["tariff_change"](prices(r["job"]), prices(job)),
                                         "reversed" if changed else "stable")

    def test_missing_or_duplicated_exposure(self):
        for study in AUDIT["STUDIES"]:
            group = AUDIT["load_panel"](study)[0][0]
            for seq in (group["sequence"][1:], group["sequence"] + group["sequence"][:1]):
                with self.assertRaises(ValueError):
                    AUDIT["cells"](study, dict(group, sequence=seq))

    def test_permutation_and_field_isolation(self):
        group = AUDIT["load_panel"](wide.STUDY)[0][0]
        before = wide.task(group, old=0)
        tariff = prices(before)
        before["streams"].reverse()
        for r in before["streams"]:
            del r["amount"], r["volume"]
        self.assertEqual(prices(before), tariff)
        self.assertEqual(len(AUDIT["possible_bills"](tariff, 22)), 10)
        for job in AUDIT["cells"](wide.STUDY, group).values():
            same = feasible(job)
            job["streams"].reverse()
            for r in job["streams"]:
                del r["prices"]
            self.assertEqual(feasible(job), same)
            self.assertEqual(intersection(tariff, 22, job),
                             feasible(wide.task(group, old=1)))

    def test_unmatched_streams_and_partial_price_changes(self):
        job = later()
        job["streams"][1]["stream"] = "A"
        for method in (feasible, prices):
            with self.assertRaises(ValueError):
                method(job)
        other = later()
        other["streams"][0] = later(True)["streams"][0]
        with self.assertRaises(ValueError):
            AUDIT["tariff_change"](prices(later()), prices(other))

    def test_bill_is_not_an_old_action_or_an_acceptance_record(self):
        group = AUDIT["load_panel"](wide.STUDY)[0][0]
        job = wide.task(group, old=0)
        candidates = AUDIT["possible_bills"](prices(job), 22)
        accepted = {b for b in candidates if execute_plan(job, b, "submitted")["delivered"]}
        self.assertEqual(len(candidates - accepted), 9)
        self.assertEqual(accepted, feasible(job))


class SyntheticControls(unittest.TestCase):
    def test_distinct_routes_same_visible_fact_bytes(self):
        histories = [practice(b) for b in (P, Q)]
        self.assertEqual(histories[0], histories[1])
        self.assertEqual(CONTROL["consistent"](histories[0]), {P, Q})
        self.assertEqual(sum(x != y for x, y in zip(P, Q)), 3)
        for job in CONTROL["practice"]():
            self.assertEqual(feasible(job), {P, Q})
            self.assertEqual(len({r["amount"] for r in job["streams"]}), 7)
            self.assertNotEqual(execute_plan(job, P, "submitted")["charges"],
                                execute_plan(job, Q, "submitted")["charges"])
        for c in (False, True):
            inputs = {CONTROL["exposure"](h, later(c)) for h in histories}
            self.assertEqual(len(inputs), 1)

    def test_one_unit_reveals_without_changing_old_menu_or_focal_receipt(self):
        for b in (P, Q):
            hidden, revealed = practice(b), practice(b, True)
            self.assertEqual(CONTROL["consistent"](revealed), {b})
            self.assertEqual(hidden[1], revealed[1])
            self.assertEqual(feasible(revealed[0]["job"]), {P, Q})
            edited = deepcopy(hidden)
            rows = edited[0]["job"]["streams"]
            j = 3 if b == P else 5
            rows[j]["volume"] += 1 if b == P else -1
            self.assertEqual(edited, revealed)
            with self.assertRaises(ValueError):
                CONTROL["consistent"]([dict(hidden[0], accepted=False), hidden[1]])

    def test_price_flip_is_affine_on_every_action(self):
        for swap in (False, True):
            a, b = (later(c, swap) for c in (False, True))
            self.assertEqual(feasible(a), feasible(b))
            for path in AUDIT["ACTIONS"]:
                costs = [execute_plan(job, path, "submitted")["cost"] for job in (a, b)]
                self.assertEqual(sum(costs), 56)

    def test_continued_eligibility_is_an_assumption(self):
        possible = CONTROL["consistent"](practice(P))
        for changed in (False, True):
            full, swapped = (later(changed, swap) for swap in (False, True))
            self.assertEqual(possible & feasible(full), {P, Q})
            self.assertEqual(possible & feasible(swapped), {Q})
            self.assertFalse(feedback(swapped, P)["accepted"])
            self.assertEqual(CONTROL["exposure"](practice(P), swapped),
                             CONTROL["exposure"](practice(Q), swapped))
            for job in (full, swapped):
                self.assertEqual(sorted(v["cost"] for v in CONTROL["menu"](job).values()),
                                 [22, 22, 24, 26, 30, 32, 34, 34])
            self.assertEqual(intersection(prices(later()), 22, full), {P, Q})
            # The bill-only filter admits a replacement that the full practice records exclude.
            self.assertEqual(intersection(prices(later()), 22, swapped), {Q, "1110000"})

    def test_summary_cannot_recover_the_action(self):
        for changed in (False, True):
            job = later(changed)
            self.assertEqual(feedback(job, P), feedback(job, Q))
            policies = CONTROL["policies"](job)
            for name, n in (("repeat", 2), ("fixed", 1), ("other", 0)):
                self.assertEqual(policies[name]["repeats"], n)
                self.assertEqual(policies[name]["excess"], [12 if changed else 0] * 2)
            self.assertEqual(policies["current_minimum"]["excess"], [0, 0])

    def test_two_equal_priors_do_not_imply_a_payoff_penalty(self):
        # Any rule fixed on the common input matches at most one of the two pasts.
        for c in (False, True):
            job = later(c)
            options = feasible(job)
            self.assertEqual(max(sum(b == h for h in (P, Q)) for b in options), 1)
            self.assertEqual(min(feedback(job, b)["cost"] for b in options), 22)
            self.assertEqual(len(options), 8)
