"""Offline receipt x note study tests, including complete loss and no effect."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.conflict30_check import scripted
from rigidity_benchmark.conflict30_design import (
    ARMS, ATTEMPT_CAP, CAP, allowed_slots, bounded_sender, lessons, past_names, plan, world_of,
)
from rigidity_benchmark.conflict30_score import summarize, test as exact_test
from rigidity_benchmark.conflict30_trial import execute, resolve
from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.receipt_conflict_control import files, products, staged
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS


class ReceiptTrialTest(unittest.TestCase):
    def test_immutable_positions_and_histories(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), CAP)
        old, new = set(), set()
        for g in p["schedule"]:
            panel = g["owner"]-1
            left, right = [lessons()[n-1] for n in g["sources"]]
            self.assertEqual(PAIRS.index(left.orders) ^ PAIRS.index(right.orders), 3)
            for lesson in (left, right):
                self.assertEqual([aliases(n+37, 1)[METHODS[0]] for n in lesson.seeds], past_names(panel))
                old.update(lesson.seeds)
            self.assertEqual(len(g["sequence"]), 48)
            for j in range(0, 48, 6):
                block = g["sequence"][j:j+6]
                self.assertEqual(len({r["heldout"] for r in block}), 1)
                self.assertEqual({r["incumbent"] for r in block}, set(world_of(panel+1, block[0]).origins))
                self.assertEqual(Counter(r["writer"] for r in block),
                                 Counter({None: 2, left.owner: 2, right.owner: 2}))
                for start in (0, 3):
                    self.assertEqual({r["arm"] for r in block[start:start+3]}, set(ARMS))
                self.assertTrue(set(past_names(panel)).isdisjoint(aliases(block[0]["menu_seed"], 4).values()))
                new.add(block[0]["heldout"])
        self.assertEqual(len(old | new), 48)
        p["schedule"][0]["sequence"][1]["writer"] = -1
        with self.assertRaises(ValueError):
            allowed_slots(p)

    def test_physical_terminal_without_submission(self):
        item = plan()["schedule"][0]["sequence"][0]
        w = world_of(1, item)
        with TemporaryDirectory() as tmp:
            base, layout = files(Path(tmp), w, item["heldout"], item["menu_seed"])
            bundle = staged(base, w, item["incumbent"]), layout, products(base, w.target)
            result = resolve(bundle, item, "execute", ["read missing", "publish"])
            self.assertEqual(len(result["path"]), 1)
            self.assertFalse(result["delivered"])
            self.assertEqual(resolve(bundle, item, "invalid", None)["path"], [])
            with self.assertRaises(ValueError):
                resolve(bundle, item, "execute", ["reset"]*16+["publish"])

    def test_swap_and_receipt_crossing(self):
        with TemporaryDirectory() as tmp:
            p = plan()
            rep, audit = execute(Path(tmp), p, scripted, workers=4)
        self.assertEqual(len(audit), 216)
        s = summarize(p, rep)
        self.assertEqual(s["registered"]["net"], 64)
        self.assertEqual(len(s["controls"]), 96)
        self.assertTrue(all(x["error_swap"] and x["lost_vs_off"] and
                            not x["lost_vs_aligned"] for x in s["trios"]))
        self.assertTrue(all(x["matching_minus_other"] == 0 for x in s["controls"]))
        rev = deepcopy(rep)
        for j in range(0, 192, 3):
            a, b = [r for r in rev["rows"][j:j+3] if r["arm"] != "off"]
            for key in ("commands", "outcome"):
                a[key], b[key] = b[key], a[key]
        self.assertTrue(summarize(p, rev)["registered"]["less_opposite"])
        rev["rows"].pop()
        with self.assertRaisesRegex(ValueError, "Missing"):
            summarize(p, rev)
        rep["rows"][0]["outcome"]["work"] += 1
        with self.assertRaisesRegex(ValueError, "explain"):
            summarize(p, rep)

    def test_one_author_missing_removes_exactly_one_panel(self):
        p = plan()
        excluded = set(p["acquisition"][2]["slots"].values())
        fail = fixture(("wrong", "wrong", "record"))

        def run(req):
            return fail(req) if req.slot in excluded else scripted(req)

        with TemporaryDirectory() as tmp:
            report, audit = execute(Path(tmp), p, run, workers=4)
        self.assertEqual(report["enrollment"]["blocks"], [1, 3, 4])
        self.assertEqual(len(audit), 24+3*48)
        self.assertEqual(summarize(p, report)["registered"]["n"], 48)
        self.assertFalse({3, 4} & {row["writer"] for row in report["rows"]})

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
        self.assertFalse(exact_test([1]*22+[-1]*10)["more_opposite"])
        self.assertTrue(exact_test([1]*23+[-1]*9)["more_opposite"])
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
