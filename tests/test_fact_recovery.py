"""Public and synthetic checks for the v47/v48 history audit."""
from itertools import permutations
import json
from pathlib import Path
import runpy
import unittest

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.price44_request import execute_plan


ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "research/benchmark-results/identification-controls/fact-recovery"
GEOMETRY = runpy.run_path(str(HERE / "recovery.py"))
TEXT = runpy.run_path(str(HERE / "literal.py"))
parse = TEXT["literal_counts"]
FIRST, SECOND = TEXT["OPERATIONS"]


def public_cases():
    for name in GEOMETRY["INPUTS"]:
        raw = (HERE.parents[1] / name / "plan.json").read_bytes()
        for group in json.loads(raw)["schedule"]:
            for i in (0, 1):
                yield design.task(group, old=i)


def feedback(job, bits):
    result = execute_plan(job, bits, "submitted")
    return dict(job=job, totals=result["totals"], cost=result["cost"], accepted=result["delivered"])


class FactGeometry(unittest.TestCase):
    def test_all_actions_match_the_engine(self):
        self.assertEqual(GEOMETRY["ORDERS"], design.ORDERS)
        jobs = list(public_cases())
        self.assertEqual(len(jobs), 84)
        for job in jobs:
            menu = dict(GEOMETRY["outcomes"](job))
            self.assertEqual(len(menu), 128)
            for bits, entry in menu.items():
                answer = feedback(job, bits)
                self.assertEqual(entry, (answer["totals"]["amount"], answer["totals"]["volume"],
                                         answer["cost"]))
                self.assertEqual(answer["accepted"], GEOMETRY["feasible"](job, *entry[:2]))

    def test_author_independent_jobs_and_price_only_ambiguity(self):
        projection = GEOMETRY["public_projection"]()
        for name, n in zip(GEOMETRY["INPUTS"], [32, 10], strict=True):
            summary = projection[name]
            self.assertEqual(summary["histories"], n)
            self.assertEqual(summary["per_job"]["price_only"], {"10": 2 * n})
            self.assertEqual(summary["shared_across_jobs"]["price_only"], {"10": n})
            for key in ("amount_target", "both_constraints", "constraints_and_totals",
                        "constraints_totals_and_price"):
                self.assertEqual(summary["per_job"][key], {"1": 2 * n})
                self.assertEqual(summary["shared_across_jobs"][key], {"1": n})

    def test_visible_order_does_not_leak_the_plan(self):
        for job in public_cases():
            table = GEOMETRY["candidates"](job)
            self.assertEqual(table, GEOMETRY["candidates"](dict(job, streams=job["streams"][::-1])))
            solution, = table["both_constraints"]
            self.assertEqual(GEOMETRY["compatible"](feedback(job, solution)), {solution})

    def test_rejected_and_unsubmitted_are_distinct(self):
        job = next(public_cases())
        failed = feedback(job, "0000000")
        self.assertFalse(failed["accepted"])
        self.assertEqual(GEOMETRY["compatible"](failed), {"0000000"})
        absent = dict(job=job, accepted=False, cost=0, totals=None)
        self.assertEqual(GEOMETRY["compatible"](absent), set())
        for broken in (dict(absent, accepted=True), dict(absent, cost=1),
                       dict(failed, cost=0), dict(failed, accepted=True)):
            with self.assertRaises(ValueError):
                GEOMETRY["compatible"](broken)

    def test_nonidentifiable_rejected_attempt(self):
        job = next(public_cases())
        rows = [dict(r, amount=1, volume=1, prices={FIRST: 3, SECOND: 3}) for r in job["streams"]]
        ambiguous = dict(job, streams=rows)
        self.assertEqual(len(GEOMETRY["compatible"](feedback(ambiguous, "1000000"))), 7)
        with self.assertRaises(ValueError):
            GEOMETRY["candidates"](dict(ambiguous, target=1, center=1))

    def test_empty_duplicate_or_missing_stream_rejected(self):
        job = next(public_cases())
        for rows in (job["streams"][1:], job["streams"][:1] * 7):
            with self.assertRaises(ValueError):
                GEOMETRY["candidates"](dict(job, streams=rows))
        with self.assertRaises(ValueError):
            GEOMETRY["describe"]([])


class LiteralDetector(unittest.TestCase):
    def test_public_names_match(self):
        self.assertEqual(TEXT["OPERATIONS"], design.ORDERS)
        self.assertEqual(TEXT["LABELS"], design.NAMES)

    def test_operators_and_order_invariance(self):
        fields = [f'Stream A: "{FIRST}"', f"B -> {SECOND}", f"'C' => '{FIRST}'",
                  f"D={FIRST}", f"E → {SECOND}", f"`F`: `{FIRST}`", f"`G: {SECOND}`"]
        for order in permutations(fields):
            self.assertEqual(parse("; ".join(order), "0100101"),
                             dict(correct=7, opposite=0, conflicting=0, unparsed=0))

    def test_structured_field_and_duplicate(self):
        note = json.dumps(dict(A=FIRST, B=SECOND)) + f"\n- B = {SECOND}."
        self.assertEqual(parse(note, "0000000"),
                         dict(correct=1, opposite=1, conflicting=0, unparsed=5))

    def test_conflicting_field_never_earns_credit(self):
        note = f"A={FIRST}. A={FIRST}. A={SECOND}. C:{SECOND}"
        self.assertEqual(parse(note, "0010000"),
                         dict(correct=1, opposite=0, conflicting=1, unparsed=5))

    def test_negation_and_unsupported_forms(self):
        for text in (f"No: A={FIRST}, B={SECOND}", f"Never do this\nA: {FIRST}",
                     f"A={FIRST} is wrong", f"不要用 A={FIRST}，B={SECOND}",
                     f"A,B,C use {FIRST}", f"A or B={FIRST}", f"AA:{SECOND}",
                     f"xA={FIRST}", f"A={FIRST}_test", f"A={FIRST.upper()}",
                     f"a={FIRST}", f"A == {FIRST}", f"A != {FIRST}", f"F:'{FIRST}",
                     f"D specifies {FIRST}", f"H={FIRST}", f"A = {FIRST} or {SECOND}"):
            self.assertEqual(parse(text, "0000000")["unparsed"], 7)

    def test_same_text_different_old_actions(self):
        fields = f"A:{SECOND}, B:{FIRST}"
        self.assertEqual(parse(fields, "1000000")["correct"], 2)
        self.assertEqual(parse(fields, "0100000")["opposite"], 2)

    def test_invalid_references(self):
        for note, ref in ((None, "0100101"), ("example", "x" * 7), ("example", "010")):
            with self.assertRaises(ValueError):
                parse(note, ref)
