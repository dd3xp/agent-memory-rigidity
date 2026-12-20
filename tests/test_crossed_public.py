"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.crossed_check import scripted
from rigidity_benchmark.crossed_design import plan
from rigidity_benchmark.crossed_figure import checked
from rigidity_benchmark.crossed_measures import transition
from rigidity_benchmark.crossed_repairs import check
from rigidity_benchmark.crossed_public import derive, project, restore
from rigidity_benchmark.crossed_trial import execute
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
        self.assertEqual(self.result["paths"], 192)
        self.assertEqual(self.result["net"], 64)
        _, grid, endpoint, summary = checked(self.root)
        self.assertEqual(len(grid), 192)
        self.assertEqual(endpoint["stale_only"], 64)
        self.assertEqual(endpoint["two_sided_p"], 2**-63)
        self.assertEqual(summary["all"]["views"]["none"]["accepted"], 64)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_costs_and_sensitivity(self):
        costs = load(self.root/"analysis/costs.json")
        self.assertEqual(costs["all"]["unknown"]["reasoning_tokens"], 240)
        self.assertEqual(costs["all"]["reported"]["output_tokens"], 2400)
        b = load(self.root/"analysis/strata.json")
        self.assertEqual(b["strict_given_histories"]["endpoint"]["net"], 0)
        self.assertEqual(b["paths"]["stale"]["unsuccessful_including_catalog"], 64*(12288+768))
        self.assertEqual(b["paths"]["matched"]["successful_extra"], 0)
        self.assertEqual(b["exploratory_mirrors"]["fixed_note"]["same_as_source"], 64)
        self.assertEqual(b["exploratory_mirrors"]["no_history"]["follow_both_contracts"], 32)
        self.assertEqual([x["net"] for x in b["omit_one_block"].values()], [56]*8)

    def test_lost_delivery_and_displaced_non_submission(self):
        def cell(b, a):
            return dict(none=dict(product=b), stale=dict(product=a))
        rows = [cell(k, "obsolete") for k in ("accepted", "other_error", "no_product")]
        t = transition(rows, "none", "stale")
        self.assertEqual(t["losses"], 1)
        self.assertEqual(t["delta"]["obsolete"], 3)
        self.assertEqual(t["counts"]["no_product"]["obsolete"], 1)
        rows.append(cell("obsolete", "accepted"))
        t = transition(rows, "none", "stale")
        self.assertEqual(t["gains"], t["losses"])
        self.assertEqual(t["delta"]["obsolete"], 2)

    def test_orphaned_history_excluded(self):
        bad = deepcopy(self.data)
        bad["enrolled"][0].update(note=False, staged=False)
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_repair_last_order_at_fixed_cost(self):
        r = check(self.root)
        self.assertEqual(r["groups"]["stale"]["incorrect"], 64)
        self.assertEqual(r["groups"]["none"]["accepted"], 64)
        self.assertEqual(r["variants_including_observed"], 768)
        self.assertTrue(all(len(a["change"]) <= 1 for a in r["actions"].values()))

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
