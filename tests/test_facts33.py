from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.facts33_check import scripted, synthetic_source
from rigidity_benchmark.facts33_design import ATTEMPT_CAP, allowed_slots, bounded_sender, plan, source_plan
from rigidity_benchmark.facts33_score import summarize
from rigidity_benchmark.facts33_trial import execute, prepare


class FactsTransfer(TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as d:
            cls.plan = plan()
            cls.source = synthetic_source(Path(d)/"old")

    def test_schedule_and_directions(self):
        self.assertFalse(self.plan["acquisition"])
        slots = allowed_slots(self.plan)
        self.assertEqual(len(slots), 128)
        self.assertTrue(set(slots).isdisjoint(r["slot"] for r in self.source["audit"]))
        self.assertEqual(Counter((r["writer"], r["arm"], r["augmented"]) for r in slots.values()),
                         Counter({(w, a, b): 4 for w in range(1, 9)
                                  for a in ("current", "stale") for b in (True, False)}))
        prior = {(r["scene"], r["side"], r["arm"]): r
                 for g in source_plan()["schedule"] for r in g["sequence"] if not r["visible"]}
        for row in slots.values():
            self.assertFalse(row["visible"])
            other = prior[row["scene"], row["side"], row["arm"]]
            for k in ("writer", "width", "target", "incumbent", "rotation", "menu_seed", "heldout"):
                self.assertEqual(row[k], other[k])
            self.assertEqual(row["augmented"], bool((self.plan["draws"]["note"] >> row["pair"] & 1) ^ row["offset"]))

    def test_all_private_pairs_differ_only_in_the_note(self):
        with TemporaryDirectory() as d:
            _, reqs, _ = prepare(Path(d), self.plan, self.source)
            pairs = {}
            for slot, row in allowed_slots(self.plan).items():
                data = deepcopy(reqs[slot].content)
                note = data.pop("saved_experience", None)
                hist = self.source["report"]["histories"][row["writer"]-1]
                self.assertEqual(data["historical_facts"], hist["facts"])
                self.assertEqual(note, hist["note"] if row["augmented"] else None)
                self.assertEqual(pairs.setdefault(row["pair"], canonical(data)), canonical(data))
            self.assertEqual(len(pairs), 64)

    def test_reject_changed_prior_wire_before_new_requests(self):
        old = deepcopy(self.source)
        old["audit"][-1]["payload_sha256"] = "0"*64
        with TemporaryDirectory() as d, self.assertRaisesRegex(ValueError, "Historical view"):
            execute(Path(d), self.plan, old, self.fail)

    def test_all_pairs_and_zero_acquisition_charges(self):
        with TemporaryDirectory() as d:
            report, audit = execute(Path(d), self.plan, self.source, scripted, workers=2)
        scores = summarize(self.plan, report)
        self.assertEqual(scores["registered"]["lost_to_j"], 32)
        self.assertEqual(scores["stable"]["repeat"]["target"], 32)
        self.assertEqual({a["phase"] for a in audit}, {"evaluation"})
        self.assertEqual(len(audit), 128)
        report["rows"][2]["augmented"] = not report["rows"][2]["augmented"]
        with self.assertRaises(ValueError):
            summarize(self.plan, report)

    def test_assignment_tamper(self):
        for k in ("writer", "side", "target", "augmented", "position", "offset", "visible", "slot"):
            value = deepcopy(self.plan)
            value["schedule"][0]["sequence"][1][k] = None
            with self.assertRaises(ValueError):
                allowed_slots(value)

    def test_stops_after_unknown_decision(self):
        calls = []
        def fail(req):
            calls.append(req.slot)
            raise RuntimeError("ambiguous")
        with TemporaryDirectory() as d, self.assertRaisesRegex(RuntimeError, "ambiguous"):
            execute(Path(d), self.plan, self.source, fail)
        self.assertEqual(len(calls), 1)

    def test_bounded_physical_attempts(self):
        calls = []
        guarded = bounded_sender(lambda *a: calls.append(1))
        args = ("", canonical(dict(generationConfig=dict(maxOutputTokens=8192))), "", "google")
        for _ in range(ATTEMPT_CAP):
            guarded(*args)
        with self.assertRaises(RuntimeError):
            guarded(*args)
        self.assertEqual(len(calls), 144)
