"""Counterexamples and end-to-end public replay for the matched repetition estimand."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_scoring import project_calls
from rigidity_benchmark.repetition import prepare, run
from rigidity_benchmark.repetition_analysis import (
    CELLS, primary, randomization_test, summarize, export,
)
from rigidity_benchmark.repetition_design import BLOCKS, MENUS, WORLDS, assignments
from rigidity_benchmark.repetition_scoring import informed_repair, projection, reconstruct
from rigidity_benchmark.runner import load, save
from rigidity_benchmark.semantic_design import RECIPE

if __package__:
    from .test_competitive import scripted_adapter
else:
    from test_competitive import scripted_adapter


def synthetic(values):
    return [{"block": b, "world": w, "level": n, "sequence": s, "panel": p,
             "informed_anchor": values.get((s, p, n), 0), "both_informed": True}
            for b, w, s, (p, n) in product(range(1, BLOCKS+1), WORLDS, ("repeat", "rotate"), MENUS)]


class Contrasts(unittest.TestCase):
    def test_exact_sign_reference_includes_ties_and_zeros(self):
        self.assertEqual(randomization_test([0]*8)["two_sided"], 1)
        self.assertEqual(randomization_test([2]*8)["extreme_or_tied"], 2)
        self.assertEqual(randomization_test([1, 1]+[0]*6)["two_sided"], 0.5)
        self.assertEqual(randomization_test([2, -2]+[0]*6)["two_sided"], 1)
        self.assertEqual(randomization_test([-3]+[1]*7)["extreme_or_tied"], 130)
        with self.assertRaises(ValueError):
            randomization_test([1]*16)

    def test_signed_components_fourth_level_excluded(self):
        effects = {("repeat", "swap", n): 1 for n in (1, 2, 3)}
        effects.update({("rotate", "fixed", 4): 1, ("repeat", "fixed", 4): -1})
        result = primary(synthetic(effects))
        self.assertEqual(result["denominator"], 48)
        self.assertEqual(result["component_numerators"]["swap"], 48)
        self.assertTrue(result["positive_swap_component"])
        self.assertEqual(result["contrast"], 1)
        self.assertEqual(result["range"], [1, 1])
        effects.update({("rotate", "swap", n): 1 for n in (1, 2, 3)})
        self.assertEqual(primary(synthetic(effects))["contrast"], 0)

    def test_fixed_only_is_not_extra_costly_reuse(self):
        rows = synthetic({("repeat", "fixed", n): -1 for n in (1, 2, 3)})
        result = primary(rows)
        self.assertEqual(result["contrast"], 1)
        self.assertFalse(result["positive_swap_component"])
        self.assertEqual(result["component_numerators"]["fixed"], -48)

    def test_incomplete_opportunity_keeps_assignment(self):
        rows = synthetic({})
        rows[0].update(informed_anchor=-1, both_informed=False)
        result = primary(rows)
        self.assertEqual(result["complete_octets"], BLOCKS*len(CELLS)-1)
        self.assertEqual(result["complete_octet_average"], 0)
        self.assertEqual(result["contrast"], 1/48)
        self.assertEqual(result["range"], [0, 1/42])
        for r in rows:
            r["both_informed"] = False
        self.assertIsNone(primary(rows)["complete_block_average"])
        with self.assertRaises(ValueError):
            primary(rows[1:])

    def test_prior_blind_error_does_not_own_later_repair(self):
        wrong = ["materialize", RECIPE["visible_events"]]
        right = ["materialize", RECIPE["latest_state"]]
        states = [{"trace_position": 0, "catalog_known": False, "repair": "feasible"},
                  {"trace_position": 1, "catalog_known": True, "minimum": {"actions": 2}, "repair": "same_batch"}]
        trace = [{"status": "materialized", "action": x} for x in (wrong, wrong, right)]
        episode = {"result": {"trace": trace}, "states": states}
        self.assertEqual(informed_repair(episode, {"contract": "latest_state"}), ("same_batch", True))
        states[1]["minimum"] = None
        self.assertEqual(informed_repair(episode, {"contract": "latest_state"}), (None, False))


class PublicReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name)
        suite = cls.root / "suite"
        cls.plan = prepare(suite)
        report, audit = run(suite, scripted_adapter, scripted=True)
        cls.report = projection(report)
        cls.ledger = project_calls(audit)
        cls.graphs = load(suite / "design.json")
        cls.rows, cls.histories = reconstruct(cls.report, cls.plan, cls.graphs, cls.ledger)

    def test_scripted_exposure_without_treatment_effect(self):
        summary, rows, pairs = summarize(self.rows, self.histories)
        self.assertEqual(len(pairs), 224)
        self.assertEqual(len(rows), 448)
        self.assertEqual(len(summary["cells"]), 28)
        self.assertEqual(summary["learning"]["twice_difference"], 8)
        self.assertEqual(summary["primary"]["contrast"], 0)
        self.assertEqual(summary["primary"]["complete_octets"], 48)
        self.assertEqual(summary["primary"]["sharp_null"]["two_sided"], 1)
        self.assertEqual(summary["all"]["joint_success"], 224)
        self.assertTrue(all(p["joint_work_delta"] == 0 for p in pairs))
        for seq in ("repeat", "rotate"):
            self.assertEqual(summary["by_price_overlap"][seq+"/fixed"]["pairs"], 48)
            self.assertEqual(summary["by_price_all_levels"][seq+"/fixed"]["pairs"], 64)

    def test_tamper_checks_and_missing_write(self):
        for key, value in (("sequence", "invented"), ("level", -1), ("block", 9)):
            with self.assertRaises(ValueError):
                summarize([self.rows[0] | {key: value}, *self.rows[1:]], self.histories)
        forged = deepcopy(self.report)
        forged["histories"][0]["old_tasks"][0]["paid_slots"] = []
        with self.assertRaisesRegex(ValueError, "Old route"):
            reconstruct(forged, self.plan, self.graphs, self.ledger)
        forged = deepcopy(self.report)
        forged["histories"][0]["write"].update(accepted=False, words=0)
        with self.assertRaisesRegex(ValueError, "Memory write"):
            reconstruct(forged, self.plan, self.graphs, self.ledger)

    def test_clean_room_export(self):
        root = self.root / "public"
        for name, obj in (("result", self.report), ("model-decisions", self.ledger),
                          ("graphs", self.graphs), ("cross-plan", self.plan)):
            save(root / (name+".json"), obj)
        raw = (root / "result.json").read_bytes()
        for field in (b'"observed_packet":', b'"saved_experience":', b'"tool_feedback":',
                      b'"workflow":', b'"historical_facts":', b'"catalog":'):
            self.assertNotIn(field, raw)
        output = self.root / "estimates"
        result = export(root, output)
        self.assertEqual(load(output / "summary.json"), result)
        self.assertEqual(len((output / "histories.csv").read_text().splitlines()), 1+len(list(assignments())))
        self.assertEqual(result["mode"], "scripted")
