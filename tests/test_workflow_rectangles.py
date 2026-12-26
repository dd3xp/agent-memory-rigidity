"""The number of calls is not a count of crossed observations."""
from itertools import product
import unittest

from rigidity_benchmark.workflow_rectangles import counterexample, observation_graph, orientation


class WorkflowRectangles(unittest.TestCase):
    def test_repeated_scenes_without_a_second_writer(self):
        edges = [(a, (a, j), j, a) for a in range(32) for j in range(8)]
        result = observation_graph(edges)
        self.assertEqual(result["components"], 32)
        self.assertEqual(result["cycle_rank"], 0)
        self.assertEqual(result["rectangles"], 0)

    def test_three_task_pairs_not_three_independent_cycles(self):
        edges = [(w, j, (2, True), "old") for w, j in product("xy", range(3))]
        graph = observation_graph(edges)
        self.assertEqual(graph["rectangles"], 3)
        self.assertEqual(graph["both_requirements"], 3)
        self.assertEqual(graph["cycle_rank"], 2)

    def test_different_histories_and_environments(self):
        edges = [(w, j, j, w) for w, j in product("xy", range(2))]
        graph = observation_graph(edges)
        self.assertEqual(graph["rectangles"], 1)
        self.assertEqual(graph["both_requirements"], 0)
        self.assertEqual(graph["same_tariff_and_width"], 0)
        self.assertEqual(graph["same_training_jobs_and_solution"], 0)

    def test_inconsistent_or_repeated_edges_stop(self):
        base = (1, "job", 4, "history")
        for second in (base, (2, "job", 3, "history"), (1, "other", 4, "changed")):
            with self.assertRaises(ValueError):
                observation_graph([base, second])

    def test_diagonal_ambiguity(self):
        self.assertEqual(orientation([1, 1, 0, 0]), "by_writer")
        self.assertEqual(orientation([1, 0, 1, 0]), "by_task")
        self.assertEqual(orientation([0, 1, 1, 0]), "unresolved")
        self.assertEqual(counterexample()["same_diagonal"],
                         {"by_writer": 1, "by_task": 1, "unresolved": 2})
        with self.assertRaises(ValueError):
            orientation([1, 0, None, 1])


class FrozenDesign(unittest.TestCase):
    def test_independent_public_reconstruction(self):
        import json
        from pathlib import Path
        from rigidity_benchmark.workflow_rectangles import design
        from rigidity_benchmark.openness47_twins import qualification

        root = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        p46 = json.loads((root/"release-v46-history-exchange"/"plan.json").read_bytes())
        p47 = json.loads((root/"release-v47-openness"/"plan.json").read_bytes())
        folder = root/"identification-controls"/"workflow-rectangles"
        actual = dict(**design(p46, p47), twins=qualification(p47))
        self.assertEqual(json.loads((folder/"design.json").read_bytes()), actual)
        counts = json.loads((folder/"verified-counts.json").read_bytes())
        self.assertEqual(actual["v46"]["full"]["rectangles"], 6 * 28)
        self.assertEqual(actual["v47"]["full"]["rectangles"], 0)
        self.assertEqual(actual["v47_matching"]["possible_pairs"], 496)
        for key in ("v46", "v47"):
            graph = actual[key]["full"]
            self.assertEqual(graph["both_requirements"], 0)
            self.assertEqual(counts[key]["verified_evaluations"], graph["exposures"]+actual[key]["controls"])
            self.assertEqual(counts[key]["workflows_shown"], graph["exposures"])
            self.assertEqual(counts[key]["distinct_workflows"], graph["writers"])
        self.assertEqual(actual["twins"]["blocks_with_common_transform"], 30)
