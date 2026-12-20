"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.competing_check import scripted
from rigidity_benchmark.competing_design import plan
from rigidity_benchmark.competing_figure import checked
from rigidity_benchmark.competing_measures import transition
from rigidity_benchmark.competing_repairs import check
from rigidity_benchmark.competing_public import derive, project, restore
from rigidity_benchmark.competing_trial import execute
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
        self.assertEqual(self.result["paths"], 160)
        self.assertEqual(self.result["net"], 64)
        _, grid, endpoint, summary = checked(self.root)
        self.assertEqual(len(grid), 160)
        self.assertEqual(endpoint["counts"]["2"], 32)
        self.assertEqual(endpoint["two_sided_p"], 2**-31)
        self.assertEqual(summary["all"]["views"]["none"]["accepted"], 32)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_costs_and_sensitivity(self):
        costs = load(self.root/"analysis/costs.json")
        self.assertEqual(costs["all"]["unknown"]["reasoning_tokens"], 208)
        self.assertEqual(costs["all"]["reported"]["output_tokens"], 2080)
        b = load(self.root/"analysis/strata.json")
        self.assertEqual(b["strict_given_histories"]["conditional"]["net"], 0)
        self.assertEqual(b["paths"]["east"]["unsuccessful_including_catalog"], 32*(12288+768))
        self.assertEqual(b["paths"]["matched"]["successful_extra"], 0)
        self.assertEqual(b["mirrors"]["stable_and_changed"]["same_as_source"], 32)
        self.assertEqual(b["mirrors"]["no_history"]["follow_both_contracts"], 16)
        self.assertEqual([x["net"] for x in b["omit_one_block"].values()], [48]*4)

    def test_lost_delivery_and_displaced_non_submission(self):
        def cell(b, a):
            return dict(none=dict(product=b), east=dict(product=a))
        rows = [cell(k, "east") for k in ("accepted", "west", "no_product")]
        t = transition(rows, "none", "east")
        self.assertEqual(t["losses"], 1)
        self.assertEqual(t["delta"]["east"], 3)
        self.assertEqual(t["counts"]["no_product"]["east"], 1)
        rows.append(cell("east", "accepted"))
        t = transition(rows, "none", "east")
        self.assertEqual(t["gains"], t["losses"])
        self.assertEqual(t["delta"]["east"], 2)

    def test_orphaned_history_excluded(self):
        bad = deepcopy(self.data)
        bad["enrolled"][0].update(note=False, staged=False)
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_repair_last_order_at_fixed_cost(self):
        r = check(self.root)
        self.assertEqual(r["groups"]["east"]["incorrect"], 32)
        self.assertEqual(r["groups"]["none"]["accepted"], 32)
        self.assertEqual(r["variants_including_observed"], 640)
        self.assertEqual(sum(len(a["change"]) == 2 for a in r["actions"].values()), 32)

    def test_matched_and_competing_paths(self):
        b = load(self.root/"analysis/strata.json")
        self.assertEqual(b["all"]["transitions"]["east_to_west"]["counts"]["east"]["west"], 32)
        self.assertEqual(b["mirrors"]["two_changed"]["same_as_source"], 32)
        swaps = [c for c in b["comparisons"] if c["before"] == "east"]
        self.assertEqual(len(swaps), 32)
        self.assertTrue(all(c["fixed_path"] and c["changed_arguments"] == 2 for c in swaps))
        for k in ("mixed", "equal"):
            self.assertEqual(b["symmetry"][k]["double"], dict(hits=16, n=16, rate=1))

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
