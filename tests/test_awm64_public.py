from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design, awm64_trial as trial
from rigidity_benchmark.awm64_blocks import primary_blocks
from rigidity_benchmark.awm64_boundary import main_boundary
from rigidity_benchmark.awm64_exposure import assess
from rigidity_benchmark.awm64_missing import panel_bounds
from rigidity_benchmark.awm64_public import _histograms, _prices, project, reproduce
from rigidity_benchmark.awm64_score import main_score
from rigidity_benchmark.awm64_transitions import price_response
from tests.test_awm64 import sample


def aggregate(plan, reports, partitions):
    summaries, post = {}, {}
    for lane, report in reports.items():
        g = plan[lane]
        support = panel_bounds(g, report["rows"], **partitions[lane])
        post[lane] = dict(support=support, exposure=assess(g, report, **partitions[lane]))
        summary = dict(support=support, complete=lane == "main35")
        if summary["complete"]:
            summary.update(scientific=main_score(g, report), price_response=price_response(g, report),
                           paired_inputs=main_boundary(g, report, lane), by_writer=primary_blocks(g, report))
        summaries[lane] = summary
    return summaries, post


def fixture():
    plan = design.build("b"*64)
    with TemporaryDirectory() as tmp:
        reports = {k: trial.lane_run(Path(tmp), k, plan[k], sample) for k in ("main31", "main35")}
    pending = reports["main31"]["rows"][7:]
    reports["main31"]["rows"] = reports["main31"]["rows"][:7]
    p = dict(main31=dict(unknown=[pending[0]["slot"]], unopened=[v["slot"] for v in pending[1:]]),
             main35=dict(unknown=[], unopened=[]))
    return plan, reports, p


class PublicTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, cls.reports, cls.partition = fixture()
        cls.summaries, cls.post = aggregate(cls.plan, cls.reports, cls.partition)
        cls.public = project(cls.plan, cls.reports, cls.partition, cls.summaries, cls.post, synthetic=True)
        cls.complete = cls.public["models"][design.MODELS["main35"]]

    def test_censored_support_is_not_a_zero_or_a_score(self):
        first = self.public["models"][design.MODELS["main31"]]
        self.assertEqual(set(first), {"support", "complete", "exposure"})
        self.assertEqual(first["support"]["observed"], 7)
        self.assertIsNone(first["exposure"]["analysis"])
        for pair in first["support"]["versus_facts"].values():
            self.assertIsNone(pair["registered_net"])
        self.assertFalse(self.public["complete_batch"])
        self.assertTrue(self.public["synthetic"])
        payload = json.dumps(self.public)
        for field in ("owner", "slot", "request", "usage", "example", "workflows", "responseId"):
            self.assertNotIn(field, payload)

    def test_anonymous_tables_match_the_original(self):
        record = json.loads(json.dumps(self.complete))
        reproduce(record)
        self.assertEqual(record["game_bills"]["8-changed"]["awm_rule"], [704, 1088, 0, 0, 0, 0])
        self.assertEqual(record["net_histograms"]["awm_lm"], [0]*6 + [32])
        self.assertEqual(record["split_histogram"], [32] + [0]*9)
        self.assertEqual(record["exposure"]["analysis"]["spread"]["right"], "1")

    def test_no_extra_private_field_or_changed_grade(self):
        for key in ("unlisted", "complete"):
            edited = deepcopy(self.summaries)
            edited["main35"][key] = "untrusted"
            with self.assertRaises(ValueError):
                project(self.plan, self.reports, self.partition, edited, self.post, synthetic=True)

    def test_detect_mutated_tables(self):
        for keys in (("game_bills", "2-changed", "procedure", 0),
                     ("net_histograms", "procedure", 6), ("coherence_histogram", 3),
                     ("split_histogram", 0), ("exposure", "analysis", "spread", "statistic"),
                     ("scientific", "assigned", "wide_minus_two", "procedure", "counts", 1)):
            edited = deepcopy(self.complete)
            target = edited
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] += 1
            with self.assertRaises(ValueError):
                reproduce(edited)

    def test_disagreements_and_real_submission_failures(self):
        reports = deepcopy(self.reports)
        full = reports["main35"]
        for n, group in enumerate(self.plan["main35"]):
            rows = {item["slot"]: item for item in full["rows"]}
            jobs = {(r["width"], r["arm"]): rows[r["slot"]]
                     for r in group["sequence"] if r["changed"]}
            for i, w in enumerate((2, 8, 16)):
                for k, arm in enumerate(design.ARMS[1:]):
                    if (i*n + k) % 4 < 2:
                        jobs[w, arm]["result"] = deepcopy(jobs[w, "facts"]["result"])
            if n == 0:
                jobs[2, "procedure"]["result"] = dict(plan=None, status="invalid", delivered=False, cost=0,
                                                     totals=None, charges={}, operations=0)
        result = project(self.plan, reports, self.partition,
                         *aggregate(self.plan, reports, self.partition), synthetic=True)
        record = result["models"][design.MODELS["main35"]]
        self.assertEqual(record["game_bills"]["2-changed"]["procedure"][2], 22)
        self.assertGreater(record["exposure"]["analysis"]["informative_pairs"], 0)
        self.assertEqual(sum(record["coherence_histogram"]), 32)
        self.assertEqual(sum(_histograms(self.plan["main35"], full)["split_histogram"]), 32)

    def test_zero_memory_support_does_not_mean_zero_effect(self):
        full = deepcopy(self.reports["main35"])
        g = self.plan["main35"]
        for h in full["histories"]:
            h["notes"]["procedure"] = None
        record = deepcopy(self.complete)
        record["scientific"] = main_score(g, full)
        record["exposure"] = assess(g, full, unknown=[], unopened=[])
        record.update(_histograms(g, full))
        reproduce(record)
        self.assertEqual(record["exposure"]["status"], "no_support")
        self.assertIsNone(record["exposure"]["analysis"])

    def test_conditioning_on_unanimous_rows_keeps_the_reference(self):
        full = deepcopy(self.reports["main35"])
        groups = self.plan["main35"]
        rows = {r["slot"]: r for r in full["rows"]}
        for i, group in enumerate(groups):
            jobs = {(r["width"], r["arm"]): rows[r["slot"]] for r in group["sequence"] if r["changed"]}
            for width in (2, 8, 16):
                for arm in design.ARMS[1:1 + (i + width) % 4]:
                    jobs[width, arm]["result"] = deepcopy(jobs[width, "facts"]["result"])
        record = deepcopy(self.complete)
        record.update(_histograms(groups, full))
        record["support"] = panel_bounds(groups, full["rows"], unknown=[], unopened=[])
        record["scientific"] = main_score(groups, full)
        record["by_writer"] = primary_blocks(groups, full)
        record["exposure"] = assess(groups, full, unknown=[], unopened=[])
        record["game_bills"] = _prices(groups, full)
        reproduce(record)
        self.assertGreater(record["exposure"]["analysis"]["split_jobs"], 0)
