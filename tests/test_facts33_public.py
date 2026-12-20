"""No private text is needed for scoring, replays or the figure."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import digest
from rigidity_benchmark.facts33_check import scripted, synthetic_source
from rigidity_benchmark.facts33_design import plan
from rigidity_benchmark.facts33_figure import checked
from rigidity_benchmark.facts33_effects import reversals, summarize
from rigidity_benchmark.facts33_public import _recount, derive, project, restore
from rigidity_benchmark.facts33_trial import execute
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
        prior = synthetic_source(cls.root/"prior")
        report, audit = execute(cls.root/"suite", cls.pl, prior, fixture, workers=4)
        cls.data, cls.ledger = project(cls.pl, report, audit, [])
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")
        cls.effects = load(cls.root/"analysis/effects.json")

    def test_figure_rejects_changes(self):
        path = self.root/"analysis/effects.json"
        self.assertEqual(checked(self.root)[1], self.effects)
        original = path.read_bytes()
        try:
            path.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                checked(self.root)
        finally:
            path.write_bytes(original)

    def test_lost_and_rescued_deliveries(self):
        self.assertEqual(self.result["paths"], 128)
        self.assertEqual(self.result["p"], 2**-31)
        self.assertEqual(self.effects["stale"]["total"]["loss"]["same_route"], 32)
        self.assertEqual(self.effects["current"]["total"]["rescue"]["same_work"], 32)
        self.assertEqual(self.effects["reversals"]["delivery_delta_joint"], {"(1, -1)": 32})
        self.assertEqual(self.effects["headroom"]["maximum_extra_j"], 32)
        self.assertEqual(self.effects["stale"]["strata"]["source_pattern"]["same"]["n"], 16)

    def test_real_cost_repairs_and_input_charges(self):
        report = load(self.root/"analysis/repairs.json")
        self.assertEqual(len(report["witnesses"]), 64)
        self.assertEqual(report["summary"]["stale_plus"]["one_argument"], 32)
        self.assertEqual(report["summary"]["current_facts"]["repairable"], 32)
        costs = load(self.root/"analysis/costs.json")
        self.assertNotIn("acquisition", costs)
        self.assertEqual(costs["facts"]["reported"]["input_tokens"], 64*30)
        self.assertEqual(costs["plus"]["reported"]["output_tokens"], 64*10)

    def test_substitution_does_not_count_as_delivery_loss(self):
        pair = dict(self.effects["matched"][0], facts="other", plus="J", transition="other->J", delivery_delta=0)
        r = summarize([pair])
        self.assertEqual((r["delta_j"], r["loss"]["total"], r["delta_t"]), (1, 0, 0))

    def test_reject_foreign_and_mispaired_actions(self):
        for change in ("privacy", "dropped", "replaced", "reordered", "slot_order", "attempt"):
            data, ledger = deepcopy(self.data), deepcopy(self.ledger)
            if change == "privacy":
                data["enrolled"][0]["text"] = "forbidden"
            elif change == "dropped":
                data["decisions"].pop()
            elif change == "replaced":
                data["decisions"][0]["commands"][0] = "read bad/operand"
            elif change == "reordered":
                data["decisions"].reverse()
            elif change == "slot_order":
                ledger.reverse()
            else:
                ledger[1]["physical_attempts"] = ledger[0]["physical_attempts"]
            with self.subTest(change=change), self.assertRaises(ValueError):
                restore(self.pl, data, ledger)

    def test_mismatched_reversals_and_p(self):
        rows, scores = restore(self.pl, self.data, self.ledger)
        with self.assertRaises(ValueError):
            _recount(rows, dict(scores["registered"], two_sided_p=1))
        broken = deepcopy(self.effects["matched"])
        broken[0]["source"] ^= 1
        with self.assertRaises(ValueError):
            reversals(broken)
