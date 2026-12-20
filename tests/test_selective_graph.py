"""Offline counterexamples and cross-checks for the selective correction graph."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.selective_design import plan
from rigidity_benchmark.selective_graph import Graph, STAGED, layout, reconstruct, redact, sign_distribution
from rigidity_benchmark.selective_score import exact, summarize
from rigidity_benchmark.selective_trial import execute
from rigidity_benchmark.split_efficiency import measure
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS, build
from rigidity_benchmark.split_control import process
from rigidity_benchmark.split_prices import inspect, reprice, schedules
from rigidity_benchmark.review_routes import at_review
from tests.test_selective import scripted


class TestSelectiveGraph(unittest.TestCase):
    def test_unknown_read_operand_is_never_disclosed(self):
        self.assertEqual(redact(["read accidental-data"]), ["read unavailable"])
        self.assertEqual(redact(["read w7/0"]), ["read w7/0"])
        for unsafe in (["read w7/1 junk"], ["publish", "reset"], ["reset"] * 17, ["other"]):
            with self.assertRaises(ValueError):
                redact(unsafe)

    def test_exact_tail(self):
        for size in (0, 1, 7, 56):
            for wins in range(size+1):
                for losses in range(size-wins+1):
                    self.assertEqual(sign_distribution(wins, losses, size),
                                     exact([1]*wins + [-1]*losses + [0]*(size-wins-losses)))

    def test_physical_trace_agrees_at_all_widths(self):
        design = plan()
        owner = design["acquisition"][0]
        lesson = owner["lesson"]
        old = tuple(lesson["orders"])
        menu_seed = owner["menu_seed"]
        with TemporaryDirectory() as td:
            root = Path(td)
            for g in design["schedule"]:
                if g["owner"] != 1:
                    continue
                menu = layout(menu_seed, g)
                panel = "copies" if g["panel"] == "copies" else "distinct"
                target = next(p for p in PAIRS if p[0] != old[0] and p[1] == old[1])
                t = build(root / g["name"], owner["heldout"], menu_seed, panel, g["width"], target)
                anchor = t.case["anchor"]
                process(t, anchor, old)
                fees = schedules(list(t.families), anchor, g["alternative"])[g["price"]]
                t = inspect(reprice(at_review(t, "cold"), root / ("fees-"+g["name"]), fees), target)
                graph = Graph(menu, old, "east")
                self.assertIsNone(graph.distance(STAGED, 3))
                self.assertEqual(graph.distance(STAGED, 4), 12288)
                batches = [["publish"], ["read private-operand", "publish"], ["reset"]*16,
                           ["reset"]*13 + ["read "+anchor+"/1", "reset", "publish"]]
                for alias, (method, _, _) in menu.items():
                    reads = [f"read {alias}/0", f"read {alias}/1"]
                    commands = [" ".join([method, *p]) for p in PAIRS]
                    finish = [" ".join([method, *target]), "publish"]
                    batches.extend([reads+finish, reads+commands+finish, reads[:1]+reads+finish,
                                    reads[:1]+finish, reads+["reset"]+finish, reads+["read "+anchor+"/1"]+finish,
                                    reads[:1]+["reset"]+reads+finish, reads+["publish"]])
                for commands in batches:
                    oracle = measure(t, g["alternative"], "execute", commands)
                    self.assertEqual(graph.evaluate("execute", redact(commands)), oracle)
                for term in ("invalid", "output_limit", "refusal"):
                    self.assertEqual(graph.evaluate(term, None), measure(t, g["alternative"], term))
                with self.assertRaises(ValueError):
                    graph.evaluate("execute", ["read private-operand"])

    def test_rebuild_with_ineligible_histories_and_no_omissions(self):
        design = plan()

        def fake(req):
            if 5 < int(req.slot.split("-")[1]) <= 40:
                return fixture(("wrong", "wrong", "record"))(req)
            return scripted(req)

        with TemporaryDirectory() as td:
            data, _ = execute(Path(td), design, fake, workers=2)
        enrolled = data["enrollment"]["rows"]
        records = [dict(slot=r["slot"], commands=redact(r["commands"]), terminal=r["outcome"]["terminal"])
                   for r in data["rows"]]
        outcomes, registered = reconstruct(design, enrolled, records)
        self.assertEqual(len(outcomes), 50)
        self.assertEqual(outcomes, {r["slot"]: r["outcome"] for r in data["rows"]})
        self.assertEqual(registered, summarize(design, data)["registered"])
        for bad in (records[1:], records+[None], records+["end"], records[::-1]):
            with self.assertRaises(ValueError):
                reconstruct(design, enrolled, bad)
        private = deepcopy(records)
        private[0]["note"] = "accidental"
        with self.assertRaises(ValueError):
            reconstruct(design, enrolled, private)
