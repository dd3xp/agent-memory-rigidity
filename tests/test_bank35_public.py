"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.bank35_check import calibration, fixtures
from rigidity_benchmark.bank35_design import plan
from rigidity_benchmark.bank35_public import derive, project, restore
from rigidity_benchmark.bank35_trial import execute
from rigidity_benchmark.bank35_repairs import check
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

    def test_signed_recovery(self):
        self.assertEqual(self.result["paths"], 192)
        self.assertTrue(self.result["joint_recovery"])
        for label in ("primary", "secondary"):
            test = self.result[label]["test"]
            self.assertEqual((test["net"], test["informative"], test["two_sided_p"]), (32, 32, 2**-31))
        for key in (b"workflow", b"historical_facts", b"saved_experience"):
            self.assertNotIn(key, canonical(self.data))

    def test_costs_and_matches(self):
        groups = load(self.root/"analysis/costs.json")
        self.assertEqual(groups["all"]["unknown"]["reasoning_tokens"], 192)
        self.assertEqual(groups["masked"]["reported"]["input_tokens"], 1920)
        s = load(self.root/"analysis/strata.json")
        self.assertEqual(s["modes"]["empty"]["controls"]["numerator"], 32)
        self.assertEqual(s["contrasts"]["empty_to_full"]["east"]["added_delivery"], 16)
        self.assertEqual(len(s["modes"]["full"]["author_pairs"]), 16)
        self.assertEqual(s["strata"]["within"]["1"]["empty"]["n"] +
                         s["strata"]["within"]["1"]["masked"]["n"] +
                         s["strata"]["within"]["1"]["full"]["n"], 64)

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
        self.assertEqual(out["variants_including_observed"], 4*192)
        self.assertEqual(out["groups"]["east_empty"]["east"], 16)
        self.assertEqual(out["groups"]["west_masked"]["west"], 16)
        self.assertEqual(out["groups"]["west_full"]["accepted"], 16)

    def test_missing_submissions_are_retained(self):
        data = deepcopy(self.data)
        data["pipe_required"] = []
        for item in data["decisions"]:
            item["commands"] = ["publish"]
        rows, stats = restore(self.pl, data, self.ledger)
        self.assertEqual(len(rows), 192)
        self.assertFalse(stats["registered"]["secondary_confirmatory"])
        test = stats["registered"]["primary"]["test"]
        self.assertEqual((test["n"], test["informative"], test["two_sided_p"]), (32, 0, 1))

    def test_rename_only_preserves_an_obsolete_product(self):
        from rigidity_benchmark.diversity_state import environment, sites
        from rigidity_benchmark.bank35_repairs import names_only
        from rigidity_benchmark.rebuild_state import EmptyGraph, products
        from rigidity_benchmark.split_release import PAIRS, build
        from rigidity_benchmark.selective_graph import ALIASES

        g = self.pl["schedule"][0]
        spec = next(x for x in g["sequence"] if x["width"] == 1 and x["arm"] == "east")
        seed = g["menu_seed"]
        target, old = PAIRS[spec["target"]], PAIRS[spec["reference"]]
        ref = build(self.root/"reference", g["heldout"], seed, "distinct", 4, target)
        task = environment(self.root/"example", ref, target, seed, 1, 0)
        graph = EmptyGraph(sites(seed, 1, 0), old, spec["goal"])
        alias = next(k.split("/")[0] for k in sorted(ALIASES) if k.split("/")[0] not in graph.menu)
        site = next(iter(graph.menu))
        for pair, expected in ((old, 0), (target, 4)):
            steps = [f"read {alias}/0", f"read {alias}/1", " ".join([graph.menu[site][0], *pair]), "publish"]
            row = dict(commands=steps, outcome=graph.evaluate("execute", steps))
            self.assertIsNone(row["outcome"]["submitted"])
            result = names_only(task, graph, old, products(task, old), row)
            self.assertEqual(len(result["trials"]), 4)
            self.assertEqual(result["deliveries"], expected)
        graph.distance.cache_clear()


class Inventory(TestCase):
    def test_shared_receipts_rejected(self):
        from rigidity_benchmark.release_inventory35 import release

        with TemporaryDirectory() as td:
            root = Path(td)
            save(root/"verification.json", dict(exit_code=0, physical_attempts=1))
            save(root/"model-decisions.json", [
                dict(model="demo", slot="one", physical_attempts=[dict(receipt_sha256="f"*64)])])
            seen = set()
            self.assertEqual(release(root, 22, seen)["models"]["demo"]["attempts"], 1)
            with self.assertRaises(ValueError):
                release(root, 23, seen)
