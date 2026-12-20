"""No live provider. Vary commands to isolate the effect of the submitted product."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.producer_design import allowed_slots, bounded_sender, plan
from rigidity_benchmark.producer_public import derive, details, project, restore, stratify
from rigidity_benchmark.producer_trial import execute
from rigidity_benchmark.producer_figure import render
from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.runner import load, save
from tests.test_incumbent import native_fixture


class PublicProducer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        cls.allowed = allowed_slots(cls.plan)
        with TemporaryDirectory() as td:
            root = Path(td)
            wire = DurableNative(root, cls.allowed, {"google": "unused"}, {"google": "fixture"},
                                 sender=bounded_sender(native_fixture()))
            report, audit = execute(root/"suite", cls.plan, wire, workers=4)
            cls.data, cls.ledger = project(cls.plan, report, audit)

    def test_three_inputs(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            for name, blob in (("plan", self.plan), ("actions", self.data), ("model-decisions", self.ledger)):
                save(root/(name+".json"), blob)
            out = root/"analysis"
            self.assertEqual(derive(root, out)["paths"], 240)
            self.assertEqual(len(load(out/"learning.json")), 16)
            self.assertEqual(load(out/"costs.json")["all"]["unknown"]["input_tokens"], 264)
            widths = load(out/"widths.json")
            self.assertEqual(len(widths), 28)
            self.assertEqual(sum(w["metrics"]["n"] for w in widths), 240)
            stats = load(out/"strata.json")
            self.assertEqual(stats["changed"]["producer"]["delivered"]["both"], 64)
            self.assertEqual(stats["single_stable"]["note"]["delivered"]["both"], 8)
            self.assertEqual(stats["stable"]["arms"]["note_a"]["success_floor"], 16*12288)
            self.assertEqual(stats["single_changed"]["producer"]["wrong_switch"]["n"], 0)
            render(root, root/"figures")
            self.assertEqual(len(load(root/"figures/manifest.json")["files"]), 2)

    def using_old(self, producers, with_workflow=False, via_a=False):
        data = deepcopy(self.data)
        index = {g["name"]: g for g in self.plan["schedule"]}
        for row in data["decisions"]:
            ident = self.allowed[row["slot"]]
            g = index[ident["folder"]]
            view, maker = ident["arm"].split("_")
            if (g["width"] < 2 or maker not in producers or ident["goal"] == "neither"
                    or (with_workflow and view != "note")):
                continue
            source = self.plan["acquisition"][g["owner"]-1]
            menu = equal_menu(source["menu_seed"], g)
            tool = next(k for k, v in menu.items() if v[0] == "materialize") if via_a else g["alternative"]
            row["commands"] = [f"read {tool}/0", f"read {tool}/1",
                               " ".join([menu[tool][0], *source["lesson"]["orders"]]), "publish"]
        rows, score, _ = restore(self.plan, data, self.ledger)
        return score["registered"], stratify(list(details(self.plan, rows)), score)

    def test_both_directions(self):
        for maker, sign in (("a", 1), ("b", -1)):
            stat, tab = self.using_old(maker)
            self.assertEqual(stat["net"], sign*64)
            self.assertEqual(stat["two_sided_p"], 2/2**64)
            self.assertEqual(stat["supports_increase"], sign > 0)
            self.assertEqual(tab["changed"]["omit_owner"]["5"]["wrong_switch"]["net"], sign*56)
            self.assertEqual(tab["changed"]["producer"]["delivered"]["net"], -sign*64)

    def test_reference_never_moves_with_assignment(self):
        stat, tab = self.using_old("ab")
        self.assertEqual(stat["net"], 0)
        self.assertEqual(stat["two_sided_p"], 1)
        self.assertEqual(tab["changed"]["producer"]["wrong_switch"]["both"], 64)
        self.assertEqual(tab["changed"]["producer"]["delivered"]["neither"], 64)

    def test_joint_event_requires_both_conditions(self):
        stat, tab = self.using_old("a", via_a=True)
        self.assertEqual(stat["net"], 0)
        self.assertEqual(tab["changed"]["producer"]["obsolete"]["net"], 64)
        self.assertEqual(tab["changed"]["arms"]["facts_a"]["failed_work"], 32*12288)

    def test_strata_keep_fact_and_workflow_separate(self):
        stat, tab = self.using_old("b", with_workflow=True)
        self.assertEqual(stat["net"], -32)
        self.assertEqual(tab["changed"]["note_minus_facts_producer_gap"]["wrong_switch"], -1)
        self.assertEqual(tab["changed"]["note_by_producer"]["b"]["wrong_switch"]["net"], 32)
        self.assertEqual(tab["changed"]["note_by_producer"]["a"]["wrong_switch"]["net"], 0)

    def test_unknown_and_incomplete_are_not_events(self):
        data = deepcopy(self.data)
        for row in data["decisions"]:
            row["commands"] = ["publish"]
        rows, score, _ = restore(self.plan, data, self.ledger)
        self.assertEqual(score["registered"]["no_contribution"], 64)
        self.assertEqual(sum(t["delivered"] for t in details(self.plan, rows)), 0)
        data["decisions"].pop()
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)

    def test_ledger_refuses_duplicates_and_unplanned_text(self):
        ledger = deepcopy(self.ledger)
        ledger.append(ledger[-1])
        with self.assertRaises(ValueError):
            restore(self.plan, self.data, ledger)
        data = deepcopy(self.data)
        data["decisions"][0]["commands"] = ["read unspecified"]
        with self.assertRaises(ValueError):
            restore(self.plan, data, self.ledger)

    def test_uniform_design_with_no_eligible_history(self):
        data = deepcopy(self.data)
        data["decisions"] = []
        for entry in data["enrolled"]:
            entry["staged"] = entry["note"] = False
        rows, stats, _ = restore(self.plan, data, self.ledger[:24])
        self.assertIsNone(stats["registered"]["two_sided_p"])
        self.assertIsNone(stratify(rows, stats)["changed"]["producer"]["wrong_switch"]["rate_gap"])
