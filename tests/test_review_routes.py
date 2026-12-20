from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.review_design import reconstruct
from rigidity_benchmark.review_paths import classify, check
from rigidity_benchmark.review_routes import at_review, breadth
from rigidity_benchmark.review_width import observed, prototype
from rigidity_benchmark.runner import load
from rigidity_benchmark.split_control import process
from rigidity_benchmark.split_release import PAIRS, build


RELEASE = Path(__file__).resolve().parents[1] / "research/benchmark-results"
PARENT = RELEASE / "release-v17-withdrawal"
REFERENCE = RELEASE / "identification-controls/review-width"


class RouteBoundaryTest(unittest.TestCase):
    def staged(self, panel="distinct", target=1):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        task = build(Path(tmp.name), 20, 32, panel, 4, PAIRS[target])
        process(task, task.case["anchor"], PAIRS[0])
        return task

    def test_cache_does_not_rewrite_history_cost_or_product(self):
        task = self.staged()
        initial = deepcopy(task.result("open"))
        cold = at_review(task, "cold")
        self.assertIsNone(cold.workspace)
        self.assertFalse(cold.staged)
        self.assertEqual(task.trail, cold.trail)
        self.assertEqual(task.candidate, cold.candidate)
        self.assertEqual(cold.result("open")["charged_work"], initial["charged_work"])
        for boundary, n in ((task, 1), (cold, 4)):
            a = breadth(boundary)
            self.assertEqual((a["best_methods"], a["near_methods"]["125"]), (n, n))
            self.assertEqual(a["reachable_methods"], 4)
        self.assertEqual(task.result("open"), initial)

    def test_action_limit_and_partial_staging(self):
        task = self.staged()
        self.assertIsNone(breadth(task, actions=1))
        self.assertEqual(breadth(task, actions=2)["minimum"], 512)
        self.assertEqual(breadth(task, actions=4)["reachable_methods"], 1)
        self.assertEqual(breadth(task, actions=5)["reachable_methods"], 4)
        task.apply([["reset"], ["read", task.case["anchor"]+"/0"]])
        self.assertEqual(breadth(task, actions=3)["minimum"], 5888 + 512)
        with self.assertRaises(ValueError):
            breadth(task, actions=20)

    def test_finished_product_and_copies(self):
        task = self.staged(target=0)
        for cache in ("warm", "cold"):
            trial = at_review(task, cache)
            self.assertIsNone(breadth(trial, actions=0))
            self.assertEqual(breadth(trial, actions=1)["minimum"], 0)
        cold = at_review(self.staged("copies"), "cold")
        paths = breadth(cold)
        self.assertEqual((paths["best_methods"], paths["best_workspaces"]), (1, 4))

    def test_physical_inputs_cannot_change(self):
        task = self.staged()
        desc = next(iter(task.families[task.workspace].values()))["file"]
        (task.root/desc["path"]).write_bytes(b"modified")
        with self.assertRaises(ValueError):
            breadth(at_review(task, "cold"))

    def test_published_counts_from_all_sites(self):
        evidence = load(REFERENCE / "check.json")
        self.assertEqual(observed(PARENT), evidence["historical"])
        self.assertEqual(prototype(), evidence["synthetic"])
        pairs = check(PARENT)
        self.assertEqual(pairs, load(REFERENCE / "paths.json"))
        self.assertEqual({r["folder"] for r in pairs["pairs"]},
                         {r["folder"] for r in evidence["historical"]["states"]})
        for arm in ("keep", "withdraw"):
            totals = pairs["all_wrong"][arm]
            self.assertEqual(sum(r["n"] for r in totals["paths"].values()), 55)
            self.assertEqual(sum(r["success_excess"] for r in totals["paths"].values()),
                             totals["work"]-totals["failure_work"]-256*totals["delivered"])

    def test_reject_changed_charges_or_paths(self):
        episodes = {e["folder"]: e for e in load(PARENT/"result.json")["episodes"]}
        with TemporaryDirectory() as tmp:
            sites = reconstruct(PARENT, Path(tmp)/"cases")
            folder, task = next((k, v[0]) for k, v in sites.items()
                                if v[0].graph_state()["candidate"] == "wrong"
                                and episodes[k]["branches"]["note"]["finals"]["keep"]["result"]["exact"])
            for key in ("additional_work", "actions"):
                episode = deepcopy(episodes[folder])
                episode["branches"]["note"]["finals"]["keep"]["result"][key] += 1
                with self.assertRaises(ValueError):
                    classify(task, episode)
