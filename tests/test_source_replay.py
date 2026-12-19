"""Exercise public v13 reconstruction, including null effects and invalid exposure claims."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.source_analysis import analyze
from rigidity_benchmark.source_design import ARMS, open_design, prepare
from rigidity_benchmark.source_replay import project_ledger, projection, reconstruct
from rigidity_benchmark.source_score import contrast, openness
from rigidity_benchmark.source_trial import run
if __package__:
    from .test_source_trial import demo_bank, repeat, simulate, trial_rows
else:
    from test_source_trial import demo_bank, repeat, simulate, trial_rows


class RebuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as t:
            r = Path(t)/"original"
            prepare(r)
            cls.graphs, cls.plan = open_design(r)
            result, audit = run(r, repeat, demo_bank(), scripted=True)
            cls.public = projection(result)
            cls.ledger = project_ledger(audit)

    def test_rebuild_and_spend(self):
        reconstruct(self.public, self.graphs, self.plan, self.ledger)
        s, rows = analyze(self.public, self.graphs, self.ledger)
        self.assertEqual((s["eligible"], s["bare_delivered"], s["physical"]), (64, 64, 0))
        self.assertEqual(s["primary"]["effect"], 1)
        self.assertEqual(s["calls"], 64*7)
        self.assertEqual(s["cells"]["A"]["matched"]["totals"]["note_B"]["direct_repair"], 32)
        self.assertEqual(s["cells"]["B"]["matched"]["versus_bare"]["note_A"]["joint_extra_work"], 8192)
        paid = sum(r["prefix_work"]+sum(r[a]["work"] for a in ARMS) for r in rows)
        self.assertEqual(s["work"]["total"], paid)

    def test_no_relabelling(self):
        ledger = deepcopy(self.ledger)
        ledger[1]["arm"] = "note_B"
        with self.assertRaises(ValueError):
            reconstruct(self.public, self.graphs, self.plan, ledger)
        fake = deepcopy(self.public)
        fake["mode"] = "model"
        with self.assertRaises(ValueError):
            reconstruct(fake, self.graphs, self.plan, self.ledger)

    def test_boundary_and_cost_tampering(self):
        for k in ("immediate", "work"):
            change = deepcopy(self.public)
            arm = change["episodes"][0]["continuations"]["bare"]
            if k == "immediate":
                arm["immediate"] = False
            else:
                arm["result"]["additional_work"] += 1
            with self.assertRaises(ValueError):
                reconstruct(change, self.graphs, self.plan, self.ledger)

    def test_no_voluntary_inspection(self):
        def reads(req):
            return simulate(req, "execute", {"actions": ["read w3/0"]})

        with TemporaryDirectory() as t:
            r = Path(t)/"original"
            prepare(r)
            out, calls = run(r, reads, demo_bank(), scripted=True)
        public, ledger = projection(out), project_ledger(calls)
        reconstruct(public, self.graphs, self.plan, ledger)
        s, rows = analyze(public, self.graphs, ledger)
        self.assertEqual((s["eligible"], s["calls"], s["bare_delivered"]), (0, 192, 0))
        self.assertEqual(s["work"]["total"], sum(r["baseline_work"] for r in rows))
        self.assertIsNone(s["primary"]["effect"])
        self.assertIsNone(s["primary"]["sharp_null"])

    def test_randomization_mixed_signs(self):
        # One pair in block 1 and two in block 2. Signed weights 2, -2, 1, 1, 1.
        rows = list(trial_rows(1, [1], True)) + list(trial_rows(2, [1, 2], True))
        rows[1]["bare"]["wrong"] = 1
        rows[1]["note_A"]["wrong"] = 0
        rows[5]["note_A"]["wrong"] = 0
        x = contrast(rows)
        tail = sum(abs(2*a+2*b+c+d+e) >= 3 for a, b, c, d, e in product((-1, 1), repeat=5))
        self.assertEqual(x["effect"], 3/8)
        self.assertEqual(x["sharp_null"]["p_two_sided"], tail/32)

    def test_crossover_requires_opposite_signs_and_full_support(self):
        rows = list(trial_rows(1, range(1, 5), False))
        for r in rows:
            r["bare"]["exact"] = int(r["level"] > 2)
            r["note_A"]["exact"] = 1 - r["bare"]["exact"]
        out = openness(rows)["delivery_effects"]
        self.assertTrue(out["note_A_on_B"]["crossover"])
        self.assertFalse(out["note_B_on_B"]["crossover"])
        self.assertEqual(out["note_B_on_B"]["upper_minus_lower"], -1)
        self.assertEqual(openness(rows[:-1])["complete_blocks"], [])
