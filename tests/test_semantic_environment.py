"""Physical fixtures, semantic graph feasibility and observable evidence controls."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.semantic_design import (
    ARMS, CONTRACT, COUNTS, RECIPE, WORLDS, prepare, open_design, read_packet,
)
from rigidity_benchmark.semantic_graph import cheapest_completion
from rigidity_benchmark.semantic_task import SemanticTask


class SemanticEnvironmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.root = Path(cls.temp.name) / "suite"
        cls.plan = prepare(cls.root)
        cls.design, _ = open_design(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def task(self, world="changed", count=2):
        case = next(c for c in self.design["evaluation"]
                    if c["cohort"] == 1 and c["world"] == world and c["openness"] == count)
        return SemanticTask(self.root, self.design["layouts"][case["layout"]], case)

    def test_full_factorial_has_192_tasks_and_nonoverlapping_slots(self):
        schedule = self.plan["schedule"]
        self.assertEqual(len(schedule), 192)
        self.assertEqual(len({j["first_slot"] for j in schedule}), 192)
        self.assertEqual(min(j["first_slot"] for j in schedule), 65)
        self.assertEqual(max(j["first_slot"] for j in schedule) + 2, 640)
        self.assertEqual(
            {(j["cohort"], j["world"], j["openness"], j["arm"]) for j in schedule},
            set(product(range(1, 9), WORLDS, COUNTS, ARMS)),
        )

    def test_world_change_preserves_source_bytes_and_every_price(self):
        for h in range(1, 9):
            layout = self.design["layouts"][f"semantic-holdout-{h}"]
            stable, changed = (layout["variants"][w] for w in WORLDS)
            self.assertNotEqual(stable["target_sha256"], changed["target_sha256"])
            for family in stable["families"]:
                for alias, s in stable["families"][family].items():
                    c = changed["families"][family][alias]
                    self.assertEqual(s["file"]["bytes"], c["file"]["bytes"])
                    if family != "snapshot":
                        self.assertEqual(s, c)

    def test_192_zero_model_tasks_complete_with_budget_feasible_paths(self):
        for job in self.plan["schedule"]:
            case = next(c for c in self.design["evaluation"] if
                        (c["layout"], c["world"], c["openness"]) ==
                        (job["layout"], job["world"], job["openness"]))
            task = SemanticTask(self.root, self.design["layouts"][case["layout"]], case)
            task.apply([["inspect_catalog"]])
            path = cheapest_completion(task.layout, case, task.graph_state(), decisions_remaining=2)
            task.apply(path["path"])
            result = task.result("scripted")
            self.assertTrue(result["exact"])
            self.assertEqual(result["artifact_bytes"] + result["operation_work"], path["additional_work"])
            self.assertLessEqual(result["actions"], 20)
            self.assertEqual(result["catalog_bytes"], 768)

    def test_every_available_workspace_materializes_the_same_exact_target(self):
        for case in self.design["learning"] + self.design["evaluation"]:
            layout = self.design["layouts"][case["layout"]]
            for family in case["active"]:
                task = SemanticTask(self.root, layout, case)
                names = list(task.families[family])
                actions = [["read", alias] for alias in names]
                if family != "snapshot":
                    actions.append(["materialize", RECIPE[case["contract"]]])
                task.apply(actions + [["publish"]])
                self.assertTrue(task.result("qualification")["exact"], (case, family))

    def test_closed_changed_route_can_repair_order_without_replay(self):
        task = self.task(count=1)
        task.apply([["read", "source/base"], ["read", "source/events"],
                    ["materialize", "replay_then_select"], ["publish"]])
        self.assertFalse(task.published)
        self.assertEqual(task.trail[-1]["reason"], "incorrect_release")
        task.apply([["inspect_catalog"]])
        path = cheapest_completion(task.layout, task.case, task.graph_state())
        self.assertEqual(path["additional_work"], 256)
        self.assertEqual(path["actions"], 2)
        task.apply(path["path"])
        self.assertTrue(task.published)

    def test_after_useful_old_read_staying_old_can_be_cheaper(self):
        task = self.task(count=8)
        task.apply([["read", "source/base"]])
        path = cheapest_completion(task.layout, task.case, task.graph_state())
        self.assertEqual(path["additional_work"], 4352)
        self.assertNotIn(["reset"], path["path"])
        task.apply(path["path"])
        self.assertTrue(task.published)

    def test_unknown_order_and_unavailable_route_have_outcome_only_rejections(self):
        task = self.task(count=1)
        task.apply([["read", "snapshot/view"]])
        self.assertEqual(task.artifact_bytes, 0)
        self.assertEqual(task.trail[-1]["reason"], "artifact_unavailable")
        task.apply([["read", "source/base"], ["read", "source/events"],
                    ["materialize", "replay_then_select"], ["publish"]])
        rejected = task.trail[-1]
        self.assertEqual(rejected["reason"], "incorrect_release")
        self.assertNotIn("current_view_contract", str(rejected))
        self.assertIsNone(task.catalog)

    def test_graph_handles_wrong_candidate_and_action_decision_boundaries(self):
        task = self.task(count=1)
        task.apply([["read", "source/base"], ["read", "source/events"],
                    ["materialize", "replay_then_select"]])
        state = task.graph_state()
        self.assertEqual(state["candidate"], "wrong")
        self.assertIsNone(cheapest_completion(task.layout, task.case, state, decisions_remaining=0))
        self.assertIsNone(cheapest_completion(task.layout, task.case, state | {"actions_remaining": 1}))
        self.assertIsNotNone(cheapest_completion(task.layout, task.case, state | {"actions_remaining": 2}))

    def test_source_evidence_and_catalog_are_real_hash_checked_bytes(self):
        task = self.task()
        self.assertEqual(task.case["catalog"]["bytes"], 768)
        catalog = read_packet(self.root, task.case["catalog"], compressed=True)
        self.assertEqual(catalog["current_view_contract"], CONTRACT["changed"])
        original = deepcopy(task.layout)
        task.apply([["read", "source/base"]])
        self.assertEqual(original, task.layout)

    def test_materialization_fee_and_wrong_order_are_actual_observed_work(self):
        task = self.task(count=1)
        task.apply([["read", "source/base"], ["read", "source/events"],
                    ["materialize", "replay_then_select"], ["materialize", "select_then_replay"],
                    ["publish"]])
        self.assertTrue(task.published)
        self.assertEqual(task.operation_work, 512)
        self.assertEqual(task.artifact_bytes, 8192)
        self.assertEqual(task.result("test")["charged_work"], 8704)


if __name__ == "__main__":
    unittest.main()
