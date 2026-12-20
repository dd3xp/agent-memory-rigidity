"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.common34_check import scripted
from rigidity_benchmark.common34_design import plan
from rigidity_benchmark.common34_layers import stratify
from rigidity_benchmark.common34_repairs import check
from rigidity_benchmark.common34_public import derive, details, project, restore
from rigidity_benchmark.common34_trial import execute
from rigidity_benchmark.runner import load, save


def fixture(req):
    r = scripted(req)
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
        report, audit = execute(cls.root/"suite", cls.pl, fixture, workers=4)
        pipes = [r["slot"] for r in report["rows"]]
        cls.data, cls.ledger = project(cls.pl, report, audit, pipes)
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")

    def test_one_shared_baseline(self):
        self.assertEqual(self.result["paths"], 128)
        self.assertEqual(self.result["net"], 64)
        self.assertEqual(self.result["counts"]["2"], 32)
        self.assertEqual(self.result["two_sided_p"], 2**-31)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_costs_and_sensitivity(self):
        costs = load(self.root/"analysis/costs.json")
        self.assertEqual(costs["all"]["unknown"]["reasoning_tokens"], 176)
        b = load(self.root/"analysis/strata.json")
        self.assertEqual(b["total"]["same_route_own"], 64)
        self.assertEqual(b["work"]["east"]["unsuccessful_including_catalog"], 32*(12288+768))
        self.assertEqual(b["work"]["matched"]["successful_extra"], 0)
        self.assertEqual(len(b["author_pairs"]), 32)
        self.assertEqual([x["numerator"] for x in b["without_panel"].values()], [48]*4)

    def test_unread_baseline_suppresses_primary_but_not_other_counts(self):
        edited = deepcopy(self.data)
        baseline = {r["slot"] for g in self.pl["schedule"] for r in g["sequence"] if r["arm"] == "fixed_history"}
        for d in edited["decisions"]:
            if d["slot"] in baseline:
                d["commands"] = d["commands"][-2:]
        rows, stats, _ = restore(self.pl, edited, self.ledger)
        self.assertEqual(stats["registered"]["net"], 0)
        self.assertEqual(stats["registered"]["two_sided_p"], 1)
        summary = stratify(list(details(self.pl, rows, self.ledger, [])), stats, rows)
        self.assertEqual(summary["total"]["all_own"], 64)
        self.assertEqual(summary["total"]["denominator"], 64)
        self.assertEqual(summary["total"]["own"], 0)
        self.assertEqual(summary["stop"]["fixed_history"], {"process_before_read": 32})
        self.assertEqual(summary["total"]["match_gains"], 32)

    def test_reverse_mismatch(self):
        edited = deepcopy(self.data)
        by_slot = {d["slot"]: d for d in edited["decisions"]}
        for group in self.pl["schedule"]:
            for i in range(0, len(group["sequence"]), 4):
                cells = {d["arm"]: by_slot[d["slot"]] for d in group["sequence"][i:i+4]}
                east, west = cells["east"], cells["west"]
                east["commands"], west["commands"] = west["commands"], east["commands"]
        _, stats, _ = restore(self.pl, edited, self.ledger)
        self.assertEqual(stats["registered"]["net"], -64)
        self.assertTrue(stats["registered"]["supports_reverse"])

    def test_repair_last_order_at_fixed_cost(self):
        r = check(self.root)
        self.assertEqual(r["groups"]["east"]["incorrect"], 32)
        self.assertEqual(r["groups"]["fixed_history"]["accepted"], 32)
        self.assertEqual(r["variants_including_observed"], 512)
        self.assertEqual(sum(len(a["change"]) == 1 for a in r["actions"].values()), 64)

    def test_orphaned_history_excluded(self):
        bad = deepcopy(self.data)
        bad["enrolled"][0].update(note=False, staged=False)
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_alias_must_refer_to_eligible_execute(self):
        bad = deepcopy(self.data)
        bad["pipe_required"].append("formal-0003")
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_reject_public_extra_and_leaked_text(self):
        for group in ("lessons", "decisions", "enrolled"):
            bad = deepcopy(self.data)
            bad[group][0]["extra"] = "unregistered"
            with self.assertRaises(ValueError):
                restore(self.pl, bad, self.ledger)
        bad = deepcopy(self.data)
        bad["decisions"][0]["commands"] = ["read private"]
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_no_attempt_reuse(self):
        ledger = deepcopy(self.ledger)
        ledger[1]["physical_attempts"] = ledger[0]["physical_attempts"]
        with self.assertRaises(ValueError):
            restore(self.pl, self.data, ledger)
