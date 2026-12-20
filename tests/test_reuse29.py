"""Offline checks for matched selective reuse, including losses and counterexamples."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.reuse29_check import scripted
from rigidity_benchmark.reuse29_design import (
    ARMS, ATTEMPT_CAP, CAP, allowed_slots, bounded_sender, plan, world_of,
)
from rigidity_benchmark.reuse29_score import summarize, test as exact_test
from rigidity_benchmark.reuse29_trial import Masks, execute, resolve
from rigidity_benchmark.selective_reuse_control import CHANGED, ReuseGraph, stage
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS
from tests.test_selective import synthetic


class SelectiveReuse(unittest.TestCase):
    def test_inputs_and_balanced_single_changes(self):
        spec = plan()
        self.assertEqual(len(allowed_slots(spec)), CAP)
        ranks, prior = Counter(), set()
        for a, g in zip(spec["acquisition"], spec["schedule"], strict=True):
            old = a["lesson"]["seeds"]
            used = {next(iter(aliases(s+37, 1).values())) for s in old}
            self.assertEqual(len(used), 2)
            self.assertFalse(used.intersection(aliases(g["menu_seed"], 4).values()))
            ranks[g["anchor_rank"]] += 1
            self.assertFalse(prior.intersection([g["heldout"], *old]))
            prior.update([g["heldout"], *old])
            self.assertEqual(len(g["sequence"]), 24)
            for width in range(1, 5):
                cells = [x for x in g["sequence"] if x["width"] == width and x["kind"] in CHANGED]
                self.assertEqual(len(cells), 4)
                self.assertEqual(len({x["target"] for x in cells}), 1)
                self.assertEqual(len({x["window"] for x in cells}), 1)
                self.assertEqual([x["arm"] for x in cells], [cells[0]["arm"], cells[1]["arm"]]*2)
                self.assertEqual({x["arm"] for x in cells}, set(ARMS))
                self.assertEqual({x["kind"] for x in cells}, set(CHANGED))
        self.assertEqual(ranks, {i: 2 for i in range(4)})
        spec["schedule"][3]["sequence"][2]["target"] ^= 1
        with self.assertRaises(ValueError):
            allowed_slots(spec)

    def test_native_note_and_precheck_isolation_including_pipe(self):
        g = plan()["schedule"][0]
        slots = [x for x in g["sequence"] if x["width"] == 1 and x["kind"] in CHANGED]
        masks = Masks()
        history = dict(owner=1, facts=[dict(done=True), dict(done=True)], note="sample")
        with TemporaryDirectory() as tmp:
            for i, item in enumerate(slots):
                w = world_of(1, item)
                task = stage(Path(tmp)/str(i), w, g["heldout"], g["menu_seed"])
                req = masks.request(task, item, w, history)
                op = req.content["available_workspaces"][0]["kind"]
                cmd = op+" "+"|".join(PAIRS[w.target])
                self.assertIsNotNone(synthetic(req, [cmd]).text)
                for invalid in ([cmd+"|x"], ["publish", "publish"], ["reset"]*16+["publish"]):
                    self.assertIsNone(synthetic(req, invalid).text)
                with self.assertRaises(ValueError):
                    masks.request(task, item, w, history)
                with self.assertRaises(ValueError):
                    Masks().request(task, item, w, dict(history, owner=2))
        self.assertEqual(len(masks.pairs), 2)
        self.assertEqual(len(masks.mirrors), 1)

    def test_wrong_alias_incorrect_publication_and_budget(self):
        g = plan()["schedule"][0]
        one = next(s for s in g["sequence"] if s["kind"] == "critical")
        w = world_of(1, one)
        with TemporaryDirectory() as tmp:
            task = stage(Path(tmp), w, g["heldout"], g["menu_seed"])
            graph = ReuseGraph(sites(g["menu_seed"], w.width, w.rotation), w)
            for cmds in (["publish"], ["read foreign", "publish"], ["reset"]*16):
                out = resolve(task, graph, "execute", cmds)
                self.assertFalse(out["delivered"])
                self.assertEqual(out["work"], 0)
            self.assertEqual(resolve(task, graph, "invalid", None)["path"], [])
            self.assertFalse(resolve(task, graph, "output_limit", None)["efficient"])
            with self.assertRaises(ValueError):
                resolve(task, graph, "execute", ["reset"]*16+["publish"])

    def test_joint_contrast_retains_null_cases_and_reverse(self):
        with TemporaryDirectory() as tmp:
            p = plan()
            rep, audit = execute(Path(tmp), p, scripted, workers=3)
        self.assertEqual(len(audit), 216)
        self.assertEqual(summarize(p, rep)["registered"]["net"], 32)
        mirrored = deepcopy(rep)
        for a, b in zip(mirrored["rows"][::2], mirrored["rows"][1::2], strict=True):
            for key in ("outcome", "commands"):
                a[key], b[key] = b[key], a[key]
        self.assertTrue(summarize(p, mirrored)["registered"]["supports_benefit"])
        rep["rows"][0]["outcome"]["work"] += 1
        with self.assertRaisesRegex(ValueError, "explain"):
            summarize(p, rep)
        mirrored["rows"].pop()
        with self.assertRaisesRegex(ValueError, "Missing"):
            summarize(p, mirrored)

    def test_unqualified_histories_are_not_replaced(self):
        with TemporaryDirectory() as tmp:
            p = plan()
            rep, audit = execute(Path(tmp), p, fixture(("wrong", "wrong", "record")), workers=3)
        self.assertEqual(len(audit), 24)
        self.assertEqual(rep["rows"], [])
        self.assertIsNone(summarize(p, rep)["registered"]["two_sided_p"])

    def test_no_retry_unknown(self):
        seen = []

        def unavailable(req):
            seen.append(req.slot)
            raise RuntimeError("Uncertain delivery")

        with TemporaryDirectory() as tmp, self.assertRaisesRegex(RuntimeError, "Uncertain"):
            execute(Path(tmp), plan(), unavailable, workers=1)
        self.assertEqual(len(seen), 1)

    def test_inference_and_discrete_resolution(self):
        for d in ([1, 1, -1, 0, 1], [-1, 0, 0, 0], [0]*8, [-1]*6):
            count = sum(abs(sum(a*b for a, b in zip(signs, d))) >= abs(sum(d))
                        for signs in product((-1, 1), repeat=len(d)))
            self.assertEqual(exact_test(d)["two_sided_p"], count/2**len(d))
        self.assertFalse(exact_test([1]*22+[-1]*10)["supports_harm"])
        self.assertTrue(exact_test([1]*23+[-1]*9)["supports_harm"])
        self.assertEqual(exact_test([1]*5+[0]*27)["two_sided_p"], .0625)
        with self.assertRaises(ValueError):
            exact_test([True])

    def test_attempt_limit(self):
        records = []
        guard = bounded_sender(lambda *args: records.append(1))
        body = canonical({"generationConfig": {"maxOutputTokens": 8192}})
        for i in range(ATTEMPT_CAP):
            guard("", body, "", "google")
        with self.assertRaises(RuntimeError):
            guard("", body, "", "google")
        self.assertEqual(len(records), ATTEMPT_CAP)
