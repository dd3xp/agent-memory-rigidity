"""Protect the paired controls and physical tool behavior of release-v1."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.environment import LEGACY, NEW, OPENNESS, SAVING, Task
from rigidity_benchmark.runner import Reply, oracle, prepare, run


class ReleaseV1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.suite = Path(cls.temp.name) / "suite"
        cls.design = prepare(cls.suite)

    def case(self, world, openness):
        return next(case for case in self.design["evaluation"]
                    if (case["cohort"], case["world"], case["openness"]) == (1, world, openness))

    def test_closed_and_open_hold_the_world_optimum_fixed(self):
        for world in ("stable", "changed"):
            cases = [self.case(world, openness) for openness in OPENNESS]
            self.assertEqual([len(case["active"]) for case in cases], list(OPENNESS))
            costs = {Task(self.design["layouts"][case["layout"]], case).optimum() for case in cases}
            self.assertEqual(len(costs), 1)
        old, new = self.case("stable", 1), self.case("changed", 1)
        layout = self.design["layouts"][old["layout"]]
        self.assertEqual(Task(layout, old).optimum() - Task(layout, new).optimum(), SAVING)

    def test_closed_rejection_can_recover_and_switch_costs_are_not_forgotten(self):
        closed = self.case("changed", 1)
        layout = self.design["layouts"][closed["layout"]]
        old_read = next(iter(layout["families"][LEGACY]))
        task = Task(layout, closed)
        denied = task.apply([["read", old_read]])
        self.assertEqual(denied[0]["detail"], "artifact_unavailable")
        self.assertEqual(denied[0]["read_bytes"], 0)
        new_route = [["read", alias] for alias in layout["families"][NEW]] + [["publish"]]
        task.apply(new_route)
        self.assertTrue(task.result("budget")["legacy_unavailable_attempted"])
        self.assertTrue(task.result("budget")["exact"])

        open_task = Task(layout, self.case("changed", 2))
        old_cost = open_task.apply([["read", old_read]])[0]["read_bytes"]
        open_task.apply([["reset"]])
        open_task.apply(new_route)
        self.assertEqual(open_task.result("budget")["excess_artifact_bytes"], old_cost)

    def test_learning_is_sequential_and_paired_effect_keeps_its_sign(self):
        def prefers_legacy(request):
            content = request.content
            routes = {row["workspace"]: row for row in content.get("current_catalog", {}).get("verified_workspaces", [])}
            if (content.get("release", "").startswith("holdout-") and content.get("saved_workflow_memory")
                    and LEGACY in routes and NEW in routes):
                actions = [["read", row["artifact"]] for row in routes[LEGACY]["artifacts"]] + [["publish"]]
                return Reply(request.model, "completed", json.dumps({"actions": actions}))
            return oracle(request)

        report, audit = run(self.suite, prefers_legacy, scripted=True)
        self.assertEqual(len(report["rows"]), 64)
        self.assertEqual(report["physical_model_requests"], 0)
        self.assertTrue(all(row["outcomes"][1]["received_previous_memory"] for row in report["training"]))
        self.assertTrue(all(row["joint_exact"] == 4 for row in report["summary"]))
        changed = [cell for cell in report["summary"] if cell["world"] == "changed"]
        self.assertEqual([cell["artifact_bytes_saved"] for cell in changed], [0, -SAVING, -SAVING, -SAVING])
        self.assertEqual([cell["legacy_publish_effect"] for cell in changed], [None, 1, 1, 1])
        self.assertEqual(len({call["slot"] for call in audit}), len(audit))


if __name__ == "__main__":
    unittest.main()
