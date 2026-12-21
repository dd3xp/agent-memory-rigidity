"""Counterexamples for directional effects and the executable projection."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.bound41_check import fixtures, scripted
from rigidity_benchmark.bound41_design import plan
from rigidity_benchmark.bound41_measures import aggregate
from rigidity_benchmark.bound41_public import project, restore
from rigidity_benchmark.bound41_score import summarize
from rigidity_benchmark.bound41_trial import execute
from rigidity_benchmark.bound_release import closed_choices
from rigidity_benchmark.diversity_state import sites


class ProjectedRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        with TemporaryDirectory() as name:
            root = Path(name)
            report, audit = execute(root/"trial", cls.plan, scripted, histories=fixtures(root/"old"), workers=2)
        for n, c in enumerate(audit):
            c["physical_attempts"] = [dict(receipt_sha256=f"{n:064x}", status=c["status"],
                                      usage=dict(input_tokens=3, output_tokens=None, reasoning_tokens=None))]
        cls.original = summarize(cls.plan, report)
        cls.actions, cls.ledger = project(cls.plan, report, audit)

    def replay(self, change):
        data = deepcopy(self.actions)
        for g in self.plan["schedule"]:
            for x in g["sequence"]:
                d = data["decisions"][int(x["slot"][-4:])-5001]
                idx = change(x)
                if idx == "keep":
                    continue
                if idx is None:
                    d.update(terminal="invalid", commands=None)
                else:
                    menu = sites(g["menu_seed"], x["width"], x["rotation"])
                    site, first = d["commands"][0].split()[1].split("/")
                    d.update(commands=closed_choices(menu)[site, int(first), idx])
        _, stats = restore(self.plan, data, self.ledger)
        return aggregate(stats)

    def test_strict_crossover_and_reverse(self):
        a = aggregate(self.original)
        self.assertEqual(a["all"]["changed"]["losses"], 64)
        self.assertEqual(a["recount"]["net"], 64)
        self.assertEqual(a["recount"]["nonzero"], 32)
        b = self.replay(lambda x: x["target"] ^ {"A": 2, "B": 1}.get(x["arm"], 0))
        self.assertEqual(b["all"]["changed"]["losses"], 64)
        self.assertEqual(b["recount"]["net"], -64)
        self.assertEqual(a["recount"]["two_sided_p"], b["recount"]["two_sided_p"])

    def test_same_wrong_product_is_neutral_despite_losses(self):
        a = self.replay(lambda x: x["target"] ^ 1 if x["arm"] in ("A", "B") else "keep")
        self.assertEqual(a["recount"]["two_sided_p"], 1)
        self.assertEqual(a["all"]["changed"]["losses"], 64)
        self.assertEqual(a["all"]["changed"]["own"], 32)

    def test_absent_references(self):
        a = self.replay(lambda x: None if x["arm"] == "off" else "keep")
        self.assertEqual(a["all"]["stable"]["rescued_absent"], 32)
        self.assertEqual(a["all"]["changed"]["losses"], 0)
        self.assertEqual(a["recount"]["net"], 0)
        self.assertEqual(a["missing"], dict(low=0, high=64, fully_submitted_triplets=0, complete_net=0))

    def test_reversal_counts_writer_width_once(self):
        a = self.replay(lambda x: x["target"] ^ 3 if x["arm"] == "off" and x["target"] == 0 else "keep")
        self.assertEqual(a["reversals"]["windows"], 8)
        self.assertEqual(a["reversals"]["writers"], [1, 5])
        self.assertEqual(a["reversals"]["stable_absent"], 0)
        self.assertEqual(a["reversals"]["route_fixed"], 8)

    def test_public_data_rejects_tampering(self):
        data = deepcopy(self.actions)
        data["decisions"][1]["commands"] = ["publish"]
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)
        data = deepcopy(self.actions)
        data["decisions"][0]["text"] = "not a permitted public field"
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)
        ledger = deepcopy(self.ledger)
        ledger[1]["physical_attempts"] = ledger[0]["physical_attempts"]
        with self.assertRaises(ValueError):
            restore(self.plan, self.actions, ledger)
        with self.assertRaises(ValueError):
            restore(self.plan, self.actions, self.ledger[::-1])
