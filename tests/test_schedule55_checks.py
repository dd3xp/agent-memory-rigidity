"""Tests of the standalone verifier on decisions made by fixed policies."""

from copy import deepcopy
from pathlib import Path
import runpy
from unittest import TestCase

from rigidity_benchmark.schedule55_score import summarize
from rigidity_benchmark.schedule55_trial import scripted
from rigidity_benchmark.rollup43_check import fixture
from tests.test_schedule55 import correct, needs_help_by, policy, simulate


ROOT = Path(__file__).resolve().parents[1]
CHECK = runpy.run_path(str(ROOT/"research/benchmark-results/release-v55-optional-schedules/check_tables.py"))["verify"]


def stand(r):
    if r.memory:
        return scripted(r)
    return fixture(r, "book_standing", {})


def only_bad_orders(r):
    if r.memory or len(r.content["history"]) < 2:
        return scripted(r)
    return fixture(r, "book_alternative", dict(rate=10, ordinal=2))


def miss_after_lookup(r):
    if "book_alternative" in r.actions() and "saved_experience" in r.content:
        return fixture(r, "book_alternative", dict(rate=15, ordinal=9999))
    return scripted(r)


def extreme(r):
    if "book_alternative" in r.actions():
        rate = 27 if "saved_experience" in r.content else 14
        return fixture(r, "book_alternative", dict(rate=rate, ordinal=1))
    return scripted(r)


def outcome(adapter):
    plan, report, _ = simulate(adapter)
    return summarize(plan, report)


class GroupCheck(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ceiling = outcome(policy(correct))

    def test_agreement_and_independent_breaks(self):
        for adapter in (stand, scripted, extreme, only_bad_orders, miss_after_lookup):
            self.assertEqual(CHECK(outcome(adapter))["pairs"], 42)
        self.assertTrue(CHECK(self.ceiling)["stop_variant"])
        for axis in ("savers", "width"):
            self.assertEqual(CHECK(outcome(needs_help_by(axis)))["forward_axes"], [axis])

    def test_component_failure(self):
        for key in ("initial_gap", "work_gap", "remaining_gap", "ties", "neither", "joint", "n"):
            x = deepcopy(self.ceiling)
            x["cells"][4][key] += 1
            with self.assertRaises(ValueError):
                CHECK(x)

    def test_no_hidden_dropout(self):
        x = outcome(miss_after_lookup)
        r = next(r for r in x["cells"] if r["width"] and not r["changed"])
        r["procedure"]["failed_work"] = 0
        with self.assertRaises(ValueError):
            CHECK(x)

    def test_reject_altered_sign_or_denominator(self):
        for key in ("numerator", "denominator", "tied", "positive"):
            x = deepcopy(self.ceiling)
            x["comparisons"][1]["direct"][key] += 1
            with self.assertRaises(ValueError):
                CHECK(x)

    def test_shape_and_stop(self):
        for target in ("extra", "fake", "drop", "n1"):
            x = deepcopy(self.ceiling)
            if target == "extra":
                x["cells"][0]["facts"]["id"] = 42
            if target == "fake":
                x["discordant_histories"] = 1
                x["retire"] = False
            if target == "drop":
                x["cells"].pop()
            if target == "n1":
                x["admissions"] = 1
            with self.assertRaises(ValueError):
                CHECK(x)
