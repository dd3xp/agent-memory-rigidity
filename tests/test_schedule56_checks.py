"""Offline checks use synthetic policies only. No private requests or replies."""

from copy import deepcopy
from pathlib import Path
from random import Random
import runpy
import unittest

from rigidity_benchmark import schedule56_design as d
from rigidity_benchmark import schedule56_score as score
from rigidity_benchmark import schedule56_trial as pilot
from rigidity_benchmark.rollup43_check import fixture
from tests.test_schedule56 import policy, simulate


CHECK = Path(__file__).resolve().parents[1] / "research" / "benchmark-results" / d.STUDY / "check_tables.py"
verify = runpy.run_path(str(CHECK))["verify"]


def grouped(bot):
    plan, report, _ = simulate(bot)
    return score.summarize(plan, report)


class GroupTests(unittest.TestCase):
    def test_choices(self):
        rational = verify(grouped(policy()))
        self.assertEqual(rational, dict(histories=3, pairs=51, stop_variant=True, forward_axes=[]))
        wide = verify(grouped(policy(lambda job, has: has and job["alternatives"] == 320)))
        self.assertEqual(wide["forward_axes"], [(3, "width"), (0, "width")])
        self.assertEqual(verify(grouped(pilot.scripted))["forward_axes"], [])

    def test_reject_aggregate_edits(self):
        x = grouped(pilot.scripted)
        verify(x)
        for metric in ("work", "surprise", "failed_work", "joint_booking", "vs_lookup", "old", "direct"):
            bad = deepcopy(x)
            bad["cells"][0]["facts"][metric] += 1
            with self.assertRaises(ValueError, msg=metric):
                verify(bad)
        for metric in ("tickets", "missing", "ordinal"):
            bad = deepcopy(x)
            bad["voluntary"][0][metric] = 5
            with self.assertRaises(ValueError, msg=metric):
                verify(bad)
        bad = deepcopy(x)
        bad["comparisons"][1]["axes"][0]["paired"]["numerator"] += 1
        with self.assertRaises(ValueError):
            verify(bad)

    def test_optional_same_old_after_look_has_sunk_cost(self):
        def bot(r):
            job = r.content.get("job", {})
            if not r.memory and "saved_experience" in r.content and "lookup" in r.actions():
                return fixture(r, "lookup", {})
            return policy()(r)
        x = grouped(bot)
        verify(x)
        sentinel = next(r for r in x["cells"] if r["start"] == "optional" and not r["changed"])
        self.assertEqual(sentinel["work_gap"], 6)
        self.assertEqual(sentinel["procedure"]["vs_cheaper"], 3)

    def test_random_policy_with_invalid_and_partial_decisions(self):
        rng = Random(71)

        def bot(r):
            if r.memory or "alternatives" not in r.content["job"] or r.content["job"]["alternatives"] in (0, 160):
                return pilot.scripted(r)
            name = rng.choice(r.actions()+["absent"])
            if name == "book_alternative":
                rate, n = rng.choice(r.content["job"]["alternatives_by_rate"])
                return fixture(r, name, dict(rate=rate, ordinal=rng.randint(1, n+1)))
            return fixture(r, name, {})

        for _ in range(3):
            verify(grouped(bot))

    def test_single_admission_stays_private_and_two_can_be_checked(self):
        for omitted in (1, 2):
            fail = set(range(1, omitted+1))
            plan = d.build("14"*32)
            ids = {h["write"] for h in plan["schedule"] if h["owner"] in fail}

            def bot(r):
                if r.slot in ids:
                    return fixture(r, "save_workflow", {})
                return policy()(r)

            x = grouped(bot)
            if omitted == 2:
                with self.assertRaises(ValueError):
                    verify(x)
            else:
                self.assertEqual(verify(x)["pairs"], 34)
