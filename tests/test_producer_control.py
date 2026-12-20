"""Method identity, decision history and submitted order are separate quantities."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.availability_state import branch
from rigidity_benchmark.method_and_order import describe, final_product
from rigidity_benchmark.producer_control import mask, prepare, receipt_request, verify_case
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.selective_control import target_for
from rigidity_benchmark.split_release import build, PAIRS
from rigidity_benchmark.split_tools import menu


class Producer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.old = PAIRS[1]
        cls.target = target_for(cls.old, "west")
        cls.task = build(Path(cls.tmp.name), 5421, 6843, "distinct", 3, cls.target)
        cls.bases = [prepare(cls.task, r["workspace"], cls.old, cls.target) for r in menu(cls.task)]

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_producers_equal_outcomes(self):
        result = verify_case(self.task, self.old, self.target)
        self.assertEqual(result["checked_routes"], 36)
        self.assertTrue(all(not branch(b, False).staged for b in self.bases))
        self.assertTrue(all(b.check() == "mismatch" for b in self.bases))

    def test_compare_rendered_inputs(self):
        reqs = [receipt_request(b, "example", [], None) for b in self.bases]
        self.assertEqual(len(set(r.wire_bytes() for r in reqs)), 3)
        self.assertEqual(len(set(map(mask, reqs))), 1)
        reqs[0].content["actual_tool_receipts"][1]["charged"] += 1
        self.assertNotEqual(mask(reqs[0]), mask(reqs[1]))
        reqs[0].content["state"]["checked_release_available"] = True
        with self.assertRaises(ValueError):
            mask(reqs[0])

    def test_corrupt_producer(self):
        broken = deepcopy(self.bases[0])
        broken.trail[2]["action"][0] = "other"
        with self.assertRaises(ValueError):
            receipt_request(broken, "example", [], None)

    def test_last_submission_not_first_read(self):
        sites = {"w1": ("materialize", 5888, "old"), "w2": ("lookup", 5888, "alternative")}
        graph = EmptyGraph(sites, self.old, "west")
        path = ["read w1/0", "reset", "read w2/0", "read w2/1",
                " ".join(["lookup", *self.target]), " ".join(["lookup", *self.old]), "publish"]
        row = dict(commands=path, outcome=graph.evaluate("execute", path))
        self.assertEqual(final_product(row), ("alternative", "lookup", self.old))
        self.assertEqual(row["outcome"]["submitted"], "neither")
        row["commands"] = path[:-1]
        row["outcome"] = graph.evaluate("execute", path[:-1])
        self.assertEqual(final_product(row), ("absent", "none", None))

    def test_keep_unsubmitted_outcomes(self):
        record = dict(method_group="absent", product="unsubmitted", group="g", goal="east",
                      arm="note_expired", method="none", history=1, width=3, first_read="none", routes=0)
        group = describe([record])
        self.assertEqual(group["summaries"]["changed"]["final"]["absent"]["n"], 1)
        self.assertEqual(group["within_scene"], {})
