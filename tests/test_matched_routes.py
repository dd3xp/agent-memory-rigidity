from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.cross_model import scripted_adapter
from rigidity_benchmark.matched_routes import allowed_slots, exposure_checks, open_design, prepare, resolve, run
from rigidity_benchmark.semantic_design import RECIPE, read_packet
from rigidity_benchmark.semantic_graph import cheapest_completion
from rigidity_benchmark.semantic_task import SemanticTask


class MatchedRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name) / "study"
        cls.plan = prepare(cls.root)
        cls.design, _ = open_design(cls.root)

    def test_scope(self):
        self.assertEqual(len(allowed_slots(self.plan)), 412)
        jobs = self.plan["schedule"]
        self.assertEqual(len(jobs), 128)
        self.assertEqual(len({j["first_slot"] for j in jobs}), len(jobs))
        self.assertEqual(sum(j["reader_kind"] == "transfer" for j in jobs), 16)
        self.assertEqual(sum(j["menu"] == "source" for j in jobs), 32)
        self.assertEqual(len(self.plan["release_digests"]), 16)

    def test_all_232_workspace_paths_and_prices(self):
        checked = 0
        for case in self.design["evaluation"]:
            layout = resolve(self.design["layouts"][case["layout"]], case)
            catalog = read_packet(self.root, case["catalog"], compressed=True)
            self.assertEqual([row["workspace"] for row in catalog["verified_workspaces"]], case["active"])
            self.assertEqual(len(case["active"]), case["openness"])
            prices = {}
            for row in catalog["verified_workspaces"]:
                name = row["workspace"]
                task = SemanticTask(self.root, layout, case)
                task.apply([["inspect_catalog"]])
                route = cheapest_completion(layout, case | {"active": [name]}, task.graph_state())
                task.apply(route["path"])
                self.assertTrue(task.published)
                self.assertEqual(task.workspace, name)
                self.assertEqual(task.catalog_bytes, 768)
                self.assertEqual(task.artifact_bytes, sum(f["bytes"] for f in row["artifacts"]))
                self.assertEqual(task.operation_work, 0 if name == "desk" and case["menu"] == "ready" else 256)
                self.assertEqual(task.artifact_bytes + task.operation_work, route["additional_work"])
                prices[name] = route["additional_work"]
                checked += 1
            self.assertEqual(prices["source"], 8448)
            self.assertEqual(min(prices.values()), 8448 if case["openness"] == 1 else 6144)
            if case["openness"] > 1:
                self.assertEqual(prices["desk"], 6144)
        self.assertEqual(checked, 232)

    def test_wrong_order_in_raw_pack_can_be_repaired_without_reread(self):
        for case in self.design["evaluation"]:
            if case["menu"] != "raw":
                continue
            layout = resolve(self.design["layouts"][case["layout"]], case)
            task = SemanticTask(self.root, layout, case)
            task.apply([["inspect_catalog"]])
            correct = RECIPE[case["contract"]]
            wrong, = set(RECIPE.values()) - {correct}
            task.apply([["read", "desk/input"], ["materialize", wrong], ["publish"]])
            self.assertFalse(task.published)
            self.assertEqual(task.trail[-1]["reason"], "incorrect_release")
            task.apply([["materialize", correct], ["publish"]])
            self.assertTrue(task.published)
            self.assertEqual(task.artifact_bytes, 5888)
            self.assertEqual(task.operation_work, 512)

    def test_full_exposure_and_leak_guard(self):
        result, _ = run(self.root, scripted_adapter, scripted=True)
        self.assertEqual(result["physical_model_requests"], 0)
        self.assertEqual(sum(e["result"]["exact"] for e in result["episodes"]), 128)
        self.assertEqual(result["exposure_checks"], {"wire_groups": 40, "content_quads": 32})
        result["episodes"][0]["initial_request_sha256"] = "leaked"
        with self.assertRaises(ValueError):
            exposure_checks(result["episodes"])
