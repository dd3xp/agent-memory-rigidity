"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.diversity_check import scripted
from rigidity_benchmark.diversity_design import plan
from rigidity_benchmark.diversity_figure import checked
from rigidity_benchmark.diversity_public import contrasts, derive, product_label, project, restore
from rigidity_benchmark.diversity_trial import execute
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
        report, audit = execute(cls.root/"suite", cls.pl, fixture)
        pipes = [r["slot"] for r in report["rows"]]
        cls.data, cls.ledger = project(cls.pl, report, audit, pipes)
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")

    def test_reproduction(self):
        self.assertEqual(self.result["paths"], 256)
        self.assertEqual(self.result["net"], 96)
        _, grid, stats, _ = checked(self.root)
        self.assertEqual(len(grid), 256)
        self.assertEqual(stats["note_only"], 96)
        self.assertEqual(stats["two_sided_p"], 2**-95)
        self.assertNotIn(b"workflow", canonical(self.data))
        self.assertNotIn(b"historical_facts", canonical(self.data))

    def test_costs_and_sensitivity(self):
        costs = load(self.root/"analysis/costs.json")
        self.assertEqual(costs["all"]["unknown"]["reasoning_tokens"], 280)
        self.assertEqual(costs["all"]["reported"]["output_tokens"], 2800)
        stats = load(self.root/"analysis/strata.json")
        self.assertEqual(stats["width_interaction"]["distribution"], {"0": 24})
        self.assertEqual(stats["changed"]["overall"]["facts"]["strict_delivered"], 0)
        self.assertEqual(stats["changed"]["overall"]["facts"]["delivered"], 96)
        self.assertEqual(stats["stable"]["overall"]["note"]["efficient"], 32)

    def test_interaction_sign(self):
        for bits in product([0, 1], repeat=4):
            rows = [dict(owner=1, goal="both", width=width, delta=w-f,
                         note={"obsolete": w}, facts={"obsolete": f})
                    for width, w, f in ((2, *bits[:2]), (4, *bits[2:]))]
            d = contrasts(rows)
            self.assertEqual(d["mean"], bits[2]-bits[3]-bits[0]+bits[1])

    def test_partial_and_old_are_distinct(self):
        for side in ("west", "east"):
            self.assertEqual(product_label("both", side), "partial")
            self.assertEqual(product_label(side, side), "accepted")
        self.assertEqual(product_label("both", "neither"), "obsolete")
        self.assertEqual(product_label("neither", "neither"), "accepted")
        self.assertEqual(product_label("both", None), "no_product")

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
