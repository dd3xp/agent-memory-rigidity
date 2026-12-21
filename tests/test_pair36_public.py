"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.pair36_check import scripted as calibration, fixtures
from rigidity_benchmark.pair36_design import plan
from rigidity_benchmark.pair36_public import derive, project, restore
from rigidity_benchmark.pair36_trial import execute
from rigidity_benchmark.pair36_repairs import check
from rigidity_benchmark.runner import load, save


def fixture(req):
    r = calibration(req)
    receipt = dict(status="completed", receipt_sha256=digest(req.slot.encode()),
                   usage=dict(input_tokens=30, output_tokens=10, reasoning_tokens=None))
    return replace(r, attempts=(receipt,))


class Reproduction(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.pl = plan()
        report, audit = execute(cls.root/"suite", cls.pl, fixture,
                                histories=fixtures(cls.root/"learning"), workers=4)
        pipes = [r["slot"] for r in report["rows"]]
        cls.data, cls.ledger = project(cls.pl, report, audit, pipes)
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")

    def test_agreement_and_limit(self):
        self.assertEqual(self.result["paths"], 128)
        self.assertEqual(self.result["net"], 64)
        self.assertEqual(self.result["two_sided_p"], 2**-31)
        for key in (b"workflow", b"historical_facts", b"saved_experience"):
            self.assertNotIn(key, canonical(self.data))

    def test_costs_and_matches(self):
        groups = load(self.root/"analysis/costs.json")
        self.assertEqual(groups["all"]["unknown"]["reasoning_tokens"], 128)
        self.assertEqual(groups["fixed_history"]["reported"]["input_tokens"], 960)
        s = load(self.root/"analysis/strata.json")
        self.assertEqual(s["total"]["numerator"], 64)
        self.assertEqual(s["total"]["same_route_own"], 64)
        self.assertEqual(len(s["author_pairs"]), 32)
        self.assertEqual(s["example_rank"]["note_first"], {"first": 32})
        self.assertEqual(s["example_rank"]["note_second"], {"second": 32})
        self.assertEqual(s["example_rank"]["east"], {"first": 16, "second": 16})
        self.assertEqual(s["by_reference"]["fixed_history"]["eligible"], 64)
        self.assertEqual(s["by_stale_side"]["west"]["eligible_own"], 32)

    def test_common_copy_null(self):
        from rigidity_benchmark.pair36_design import sources
        from rigidity_benchmark.split_release import PAIRS
        data = deepcopy(self.data)
        for j, x in enumerate(data["decisions"]):
            spec = self.pl["schedule"][j//32]["sequence"][j%32]
            if spec["arm"] in {"east", "west"}:
                product = PAIRS[sources(spec["target"])[spec["first_example"]]]
                x["commands"][-2] = " ".join([x["commands"][-2].split()[0], *product])
        rows, stats = restore(self.pl, data, self.ledger)
        self.assertEqual(stats["registered"]["net"], 0)
        self.assertEqual(stats["registered"]["two_sided_p"], 1)
        self.assertEqual(sum(not r["outcome"]["delivered"] for r in rows), 64)

    def test_no_free_text_or_reordered_inputs(self):
        for change in ("swap", "leak", "extra", "input"):
            data = deepcopy(self.data)
            item = data["decisions"][0]
            if change == "swap":
                data["decisions"].reverse()
            if change == "leak":
                item["commands"][0] = "read not-a-workspace/0"
            if change == "extra":
                data["extra"] = True
            if change == "input":
                item["note"] = "not allowed"
            with self.subTest(change=change), self.assertRaises(ValueError):
                restore(self.pl, data, self.ledger)

    def test_unique_receipts(self):
        ledger = deepcopy(self.ledger)
        ledger[1]["physical_attempts"] = ledger[0]["physical_attempts"]
        with self.assertRaises(ValueError):
            restore(self.pl, self.data, ledger)

    def test_repair_witnesses(self):
        out = check(self.root)
        self.assertEqual(out["variants_including_observed"], 4*128)
        self.assertEqual(out["groups"]["east"]["east"], 32)
        self.assertEqual(out["groups"]["west"]["west"], 32)
        self.assertEqual(out["groups"]["matched"]["accepted"], 32)

    def test_missing_submissions_are_retained(self):
        data = deepcopy(self.data)
        data["pipe_required"] = []
        for item in data["decisions"]:
            item["commands"] = ["publish"]
        rows, stats = restore(self.pl, data, self.ledger)
        self.assertEqual(len(rows), 128)
        test = stats["registered"]
        self.assertEqual((test["n"], test["net"], test["two_sided_p"]), (32, 0, 1))
