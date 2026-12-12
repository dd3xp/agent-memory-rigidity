"""Validate clustered estimates and the source-preserving study configuration."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import count_analysis as base
from rigidity_benchmark import count_disclosure as engine
from rigidity_benchmark import count_replication as study
from rigidity_benchmark import count_replication_analysis as analysis
from rigidity_benchmark.runner import load
from rigidity_benchmark.environment import ARMS


class CountReplicationAnalysisTests(unittest.TestCase):
    def test_cluster_bootstrap_is_seeded_and_keeps_missing_histories_unknown(self):
        estimate = analysis.uncertainty([1, 0, None, 0, 0, 0, 0, 0])
        self.assertEqual(estimate, analysis.uncertainty([1, 0, None, 0, 0, 0, 0, 0]))
        self.assertEqual((estimate["histories"], estimate["bootstrap_resamples"]), (7, 10000))
        self.assertAlmostEqual(estimate["mean"], 1 / 7)
        self.assertIsNone(analysis.uncertainty([None])["mean"])
        self.assertIsNone(analysis.uncertainty([.5])["history_percentiles_95"])

    def test_leave_one_out_preserves_sign_and_exposes_single_history_dependence(self):
        rows = [{"cohort": h, "eight_minus_two": .5 if h == 1 else 0} for h in range(1, 9)]
        endpoints = {"by_history": rows}
        result = analysis.leave_one_out(endpoints)
        self.assertEqual(result[0]["omitted_history"], 1)
        self.assertEqual(result[0]["estimates"]["eight_minus_two"], {"histories": 7, "mean": 0})
        self.assertAlmostEqual(result[1]["estimates"]["eight_minus_two"]["mean"], .5 / 7)

    def test_eight_history_paired_contrast_and_order_are_complete(self):
        records = [dict(cohort=h, world=w, openness=k, visibility=v, early_attempt=0)
                   for h, w, k, v in product(range(1, 9), base.WORLD_STATES, base.OPENNESS, base.VISIBILITY)]
        for r in records:
            if r["cohort"] == 1 and r["visibility"] == "count_only" and r["openness"] == 8:
                r["early_attempt"] = 1
        output = base.contrast(records, "early_attempt", histories=tuple(range(1, 9)), estimate=analysis.uncertainty)
        self.assertEqual([r["eight_minus_two"] for r in output["by_history"]], [1, 0, 0, 0, 0, 0, 0, 0])
        endpoints = analysis.history_endpoints(output)
        self.assertEqual(endpoints["estimates"]["eight_minus_two"]["mean"], .125)
        self.assertEqual(endpoints["by_history"][0]["mean_interaction_all_routes"], .25)
        self.assertAlmostEqual(endpoints["by_history"][0]["mean_interaction_open_routes"], 1/3)

    def test_pairwise_action_counts_compare_the_same_observed_tasks(self):
        rows = []
        for slot, (h, w, k, cue, arm) in enumerate(product(range(1, 9), base.WORLD_STATES,
                                                         base.OPENNESS, base.VISIBILITY, ARMS)):
            workflow = arm == "solidified"
            rows.append(dict.fromkeys(base.BEHAVIOR, False) | dict(
                cohort=h, layout=f"layout-{h}", world=w, openness=k, visibility=cue, arm=arm,
                facts_sha256=f"facts-{h}", catalog_sha256=f"catalog-{h}-{w}-{k}",
                minimum_artifact_bytes=100, memory_exposed=workflow, observed=True,
                status="published", exact=True, workspace="wide", artifact_bytes=100,
                catalog_bytes=0, total_read_bytes=100, first_slot=slot % 32 + 1,
                actions=1 + h * int(workflow) + int(workflow and cue == "count_only"),
                queries=0 if workflow and cue == "count_only" else 1, invalid_actions=0))
        output, memory, disclosure = analysis.derive(rows, study.SPEC)
        effect = output["paired_actions"]["workflow_minus_facts"]["count_only"]
        self.assertEqual(effect, {"jointly_exact": 64, "actions": 5.5, "queries": -1, "invalid_actions": 0})
        self.assertTrue(all(p["actions"] == 1 for p in disclosure if p["arm"] == "solidified"))

    def test_published_pilot_analysis_reproduces_byte_identically(self):
        public = Path("research/benchmark-results/release-v2-count-disclosure-20261212")
        with TemporaryDirectory() as temp:
            out = Path(temp) / "analysis"
            base.export(public, out)
            for name in ("count-analysis.json", "episodes.csv", "memory-pairs.csv",
                         "disclosure-pairs.csv", "history-contrasts.csv"):
                self.assertEqual((out / name).read_bytes(), (public / name).read_bytes(), name)


if __name__ == "__main__":
    unittest.main()
