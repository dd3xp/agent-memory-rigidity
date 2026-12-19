from copy import deepcopy
from itertools import product
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_scoring import project_calls
from rigidity_benchmark.repair import open_design, prepare, run
from rigidity_benchmark.repair_analysis import analyze, classify, endpoint, randomization
from rigidity_benchmark.repair_scoring import projection, reconstruct
from rigidity_benchmark.semantic_design import RECIPE
if __package__:
    from .test_repair import reject_then_fix, simulate
else:
    from test_repair import reject_then_fix, simulate


def switched(req):
    c = req.content
    if req.memory or not c.get("saved_experience") or c["decisions_left"] != 1:
        return reject_then_fix(req)
    state = c["state"]
    work = next(e for e in c["current_catalog"]["verified_workspaces"] if e["workspace"] != state["workspace"])
    op = next(e for e in c["actual_tool_receipts"] if e["status"] == "materialized")
    commands = ["reset"] + ["read " + a["artifact"] for a in work["artifacts"]]
    return simulate(req, "execute", {"actions": commands + [work["kind"] + " " + op["action"][1], "publish"]})


class RepairAnalysisTest(unittest.TestCase):
    def test_exact_history_weights_and_ties(self):
        groups = [[1], [1, -1, -1], [-1, 0], [0, 0, 0, 0]]
        observed = randomization(groups)
        weights = [d * (12 // len(g)) for g in groups for d in g if d]
        reference = [sum(s*w for s, w in zip(signs, weights)) for signs in product((-1, 1), repeat=len(weights))]
        self.assertEqual(observed["p_two_sided"], mean(abs(v) >= abs(sum(weights)) for v in reference))
        self.assertEqual(randomization([[0], [0, 0]])["p_two_sided"], 1)
        self.assertIsNone(randomization([]))
        pairs = [{"cohort": i, "facts": {"repeat": int(d < 0)}, "procedure": {"repeat": int(d > 0)}}
                 for i, g in enumerate(groups, 1) for d in g]
        totals = endpoint(pairs, "repeat")
        self.assertEqual(totals["histories"], 4)
        self.assertAlmostEqual(totals["history_mean"], mean(map(mean, groups)))
        self.assertNotEqual(totals["history_mean"], totals["pair_mean"])
        self.assertIsNone(endpoint([], "repeat")["history_mean"])

    def test_no_operation_and_later_correction(self):
        old = {"action": ["materialize", RECIPE["latest_state"]], "state": {"workspace": "w3"},
               "status": "materialized"}
        new = old | {"action": ["materialize", RECIPE["visible_events"]]}
        prefix = {"trace": [old]}
        suffix = {"trace": [], "status": "invalid_response", "exact": False, "additional_work": 0}
        c = classify(prefix, suffix)
        self.assertEqual((c["repeat"], c["no_operation"], c["correct"]), (0, 1, 0))
        later = classify(prefix, suffix | {"trace": [old, new], "status": "published", "exact": True})
        self.assertEqual((later["repeat"], later["exact"], later["correct"]), (1, 1, 0))

    def test_graph_reconstruction_and_duplicate_prefix_guard(self):
        with TemporaryDirectory() as d:
            root = Path(d)/"source"
            prepare(root)
            graphs, plan = open_design(root)
            private, audit = run(root, switched, scripted=True)
            public, ledger = projection(private), project_calls(audit)
            reconstruct(public, graphs, plan, ledger)
            summary, rows = analyze(public)
            self.assertEqual(len(rows), 128)
            self.assertEqual(summary["primary"]["history_mean"], 1)
            self.assertEqual(summary["worlds"]["changed"]["net"]["switch_repeat"], 64)
            self.assertEqual(summary["worlds"]["stable"]["net"]["exact"], -64)
            self.assertEqual(summary["work"]["paired_facts"], 256 * 128)
            self.assertEqual(summary["work"]["shared_prefixes"], 6912 * 128)
            altered = deepcopy(public)
            altered["episodes"][0]["continuations"]["facts"]["result"]["additional_work"] += 1
            with self.assertRaises(ValueError):
                reconstruct(altered, graphs, plan, ledger)
            swapped = deepcopy(public)
            swapped["episodes"][0]["gate"]["order"].reverse()
            with self.assertRaises(ValueError):
                reconstruct(swapped, graphs, plan, ledger)
