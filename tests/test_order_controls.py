import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.cross_model import prepare, open_design
from rigidity_benchmark.native_tools import STUDY
from rigidity_benchmark.order_controls import controls, behavior_bin, fixed_batch_swap
from rigidity_benchmark.semantic_task import SemanticTask


class OrderControlTests(unittest.TestCase):
    def test_menu_and_indistinguishable_readback_cases(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "physical"
            prepare(root, study=STUDY)
            (root / "graphs.json").write_bytes((root / "design.json").read_bytes())
            stats = controls(root)
            menus = stats["route_menus_after_inspection"]
            self.assertEqual(stats["verified_workspace_paths"], 240)
            self.assertEqual(menus["1"]["source_premium"], 0)
            for n in (2, 4, 8):
                menu = menus[str(n)]
                self.assertEqual(menu["minimum_after_catalog"], 6144)
                self.assertEqual(menu["within_ten_percent"], 1)
                self.assertEqual(menu["source_premium"], 2304)
            rows = stats["synthetic_witnesses"]
            self.assertEqual(rows[1]["trace"], rows[2]["trace"])
            self.assertEqual(rows[1]["work"], rows[2]["work"])
            self.assertNotEqual(rows[1]["label"], rows[2]["label"])
            self.assertFalse(rows[3]["exact"])
            self.assertEqual(behavior_bin(True, None, False, True, True), "wrong_order_readback_unmeasured")
            self.assertEqual(behavior_bin(True, True, None, True, True), "order_bypassed_or_unobserved")

    def test_swap_never_invents_unseen_model_actions(self):
        with TemporaryDirectory() as d:
            root = Path(d) / "physical"
            prepare(root, study=STUDY)
            design, _ = open_design(root)
            case = next(c for c in design["evaluation"] if c["world"] == "changed")
            layout = design["layouts"][case["layout"]]
            task = SemanticTask(root, layout, case)
            task.apply([["inspect_catalog"]])
            task.apply([["read", "source/base"], ["read", "source/events"],
                        ["materialize", "replay_then_select"], ["publish"]])
            row = {"first_slot": 57, "cohort": 1, "openness": 1, "reader_kind": "origin",
                   "world": "changed", "arm": "procedure", "result": task.result("decision_budget"),
                   "states": [{"trace_position": 0, "catalog_known": False},
                              {"trace_position": 1, "catalog_known": True, "minimum": {"additional_work": 8448}}]}
            check = fixed_batch_swap(root, layout, case, row)
            self.assertTrue(check["swapped_exact_in_same_decision"])
            self.assertFalse(row["result"]["exact"])
            row["states"].append({"trace_position": 4, "catalog_known": True})
            self.assertFalse(fixed_batch_swap(root, layout, case, row)["eligible"])
