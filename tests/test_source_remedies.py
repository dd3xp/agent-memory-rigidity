"""Offline graph interventions on known policies."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.source_design import open_design, prepare
from rigidity_benchmark.source_remedies import diagnose
from rigidity_benchmark.source_replay import projection
from rigidity_benchmark.source_trial import run
if __package__:
    from .test_source_trial import demo_bank, repeat
else:
    from test_source_trial import demo_bank, repeat


class SourceRemediesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as d:
            r = Path(d)/"release"
            prepare(r)
            cls.graphs, cls.plan = open_design(r)
            cls.report = projection(run(r, repeat, demo_bank(), scripted=True)[0])

    def test_order_only_witness(self):
        summary = diagnose(self.report, self.graphs, self.plan)
        self.assertEqual(summary["all_gated"], dict(
            wrong_first=64, verified=64, available=64, eventually_fixed=64, not_delivered=0,
            extra_work_fixed=64*256, extra_work_unfinished=0, minimum_cost_fixes=64))
        self.assertEqual(summary["matched"]["B"]["note_A"]["from_correct"]["verified"], 32)

    def test_never_count_unpublished_order_as_verified_rejection(self):
        modified = deepcopy(self.report)
        e = modified["episodes"][0]
        a = "note_B" if e["current"] == "A" else "note_A"
        e["continuations"][a]["result"]["trace"][3]["reason"] = "invalid_batch"
        summary = diagnose(modified, self.graphs, self.plan)
        self.assertEqual(summary["all_gated"]["verified"], 63)
        self.assertEqual(summary["all_gated"]["wrong_first"], 64)
