"""Synthetic end-to-end replay and rejection of edited public histories."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.incumbent_design import allowed_slots, plan
from rigidity_benchmark.incumbent_old_paths import encode
from rigidity_benchmark.incumbent_public import cost, derive, details, project, restore, stratify
from rigidity_benchmark.incumbent_trial import execute
from rigidity_benchmark.runner import load, save
from tests.test_incumbent import native_fixture


class PublicIncumbent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = plan()
        with TemporaryDirectory() as td:
            root = Path(td)
            agent = DurableNative(root, allowed_slots(cls.layout), {"google": "unused"}, {"google": "fixture"},
                                  sender=native_fixture())
            data, calls = execute(root/"suite", cls.layout, agent, workers=4)
            cls.public, cls.ledger = project(cls.layout, data, calls)

    def test_from_finite_data(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            save(root/"plan.json", self.layout)
            save(root/"actions.json", self.public)
            save(root/"model-decisions.json", self.ledger)
            score = derive(root, root/"derived")
            self.assertEqual((score["paths"], score["n"], score["two_sided_p"]), (192, 64, 1))
            self.assertEqual(len(load(root/"derived"/"learning.json")), 16)
            self.assertEqual(load(root/"derived"/"costs.json")["all"]["physical_requests"], 216)
            self.assertNotIn("Compare the evidence", str(self.public))

    def test_alternate_direction(self):
        public = deepcopy(self.public)
        for g in self.layout["schedule"]:
            for d in g["sequence"]:
                if d["goal"] != "neither" and d["arm"] == "note":
                    k = int(d["slot"].split("-")[1]) - 25
                    public["decisions"][k]["commands"] = ["publish"]
        rows, stats, _ = restore(self.layout, public, self.ledger)
        self.assertEqual(stats["registered"]["net"], 64)
        items = list(details(self.layout, rows))
        self.assertTrue(all(r["first_arm"] == items[i-i%2]["arm"] for i, r in enumerate(items)))
        detail = stratify(items, stats)
        self.assertEqual(detail["contrasts"]["changed"]["facts_to_note"],
                         [dict(facts="other_delivery", note="direct", n=64)])
        changed = detail["contrasts"]["changed"]
        self.assertEqual(changed["work_breakdown"]["facts"]["required_on_success"], 64*12288)
        self.assertEqual(changed["work_breakdown"]["note"]["common_work"], 64*13056)
        self.assertEqual(changed["paired_direct_loss"]["note_failed_direct"], 64)
        self.assertNotIn("paired_direct_loss", detail["contrasts"]["stable"])
        self.assertTrue(all(v["omitting"] == 56 for v in detail["history"].values()))

    def test_missing_or_wrong_lesson(self):
        public = deepcopy(self.public)
        public["lessons"][0]["executed"] = ["publish"]
        with self.assertRaises(ValueError):
            restore(self.layout, public, self.ledger)
        self.assertEqual(encode(["read", "arbitrary"]), "read unavailable")
        public["lessons"][0]["executed"] = ["read arbitrary"]
        with self.assertRaises(ValueError):
            restore(self.layout, public, self.ledger)

    def test_retry_and_duplicate_receipts(self):
        calls = deepcopy(self.ledger)
        attempts = calls[0]["physical_attempts"]
        attempts.insert(0, dict(status="http_429", receipt_sha256="a"*64,
                                usage={k: None for k in attempts[0]["usage"]}))
        restore(self.layout, self.public, calls)
        self.assertEqual(cost(self.layout, calls)["all"]["physical_requests"], 217)
        attempts[0]["receipt_sha256"] = attempts[-1]["receipt_sha256"]
        with self.assertRaises(ValueError):
            restore(self.layout, self.public, calls)

    def test_no_eligible_histories(self):
        public = deepcopy(self.public)
        public["decisions"] = []
        for row in public["enrolled"]:
            row.update(deliveries=0, staged=False)
        for lesson in public["lessons"]:
            lesson["executed"] = ["publish"]
        records, stats, old = restore(self.layout, public, self.ledger[:24])
        self.assertFalse(records)
        self.assertIsNone(stats["registered"]["two_sided_p"])
        self.assertEqual(len(old), 16)
        self.assertTrue(all(x["outcome"] == "incorrect_release" and x["work"] == 768 for x in old))
        with self.assertRaises(ValueError):
            restore(self.layout, public, self.ledger)

    def test_figure_and_enrollment(self):
        from rigidity_benchmark.incumbent_figure import data, render
        with TemporaryDirectory() as td:
            root = Path(td)
            save(root/"plan.json", self.layout)
            save(root/"actions.json", self.public)
            save(root/"model-decisions.json", self.ledger)
            derive(root, root/"analysis")
            self.assertEqual(len(data(root)[1]), 96)
            try:
                import matplotlib
            except ImportError:
                self.skipTest("Rendering requires matplotlib")
            render(root, root/"figures")
            self.assertTrue((root/"figures"/"incumbent.pdf").is_file())
