"""Offline tests for visibility swaps, crossed authors and loss of eligibility."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.compvis32_check import scripted
from rigidity_benchmark.compvis32_design import (
    ARMS, ATTEMPT_CAP, CAP, allowed_slots, bounded_sender, lessons, past_names, plan, world_of,
)
from rigidity_benchmark.compvis32_score import summarize
from rigidity_benchmark.receipt_visibility_control import EDGES
from rigidity_benchmark.compvis32_trial import execute, resolve
from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.receipt_conflict_control import files, products, staged
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS


class VisibilityTrialTest(unittest.TestCase):
    def test_immutable_positions_and_histories(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), CAP)
        old, new, all_pairs, writers = set(), set(), set(), Counter()
        for g in p["schedule"]:
            panel = g["owner"]-1
            left, right = [lessons()[n-1] for n in g["sources"]]
            self.assertEqual(tuple(PAIRS.index(h.orders) for h in (left, right)), EDGES[panel])
            for lesson in (left, right):
                self.assertEqual([aliases(n+37, 1)[METHODS[0]] for n in lesson.seeds], past_names(panel))
                old.update(lesson.seeds)
            self.assertEqual(len(g["sequence"]), 48)
            for j in range(0, 48, 12):
                block = g["sequence"][j:j+12]
                self.assertEqual(len({(r["heldout"], r["menu_seed"]) for r in block}), 1)
                self.assertEqual({r["target"] for r in block}, set(EDGES[panel]))
                self.assertTrue(set(past_names(panel)).isdisjoint(aliases(block[0]["menu_seed"], 4).values()))
                new.add(block[0]["heldout"])
                for start in (0, 6):
                    self.assertEqual(len({r["visible"] for r in block[start:start+3]}), 1)
                    self.assertEqual({r["arm"] for r in block[start:start+3]}, set(ARMS))
                for k in (0, 1, 2, 6, 7, 8):
                    a, b = block[k], block[k+3]
                    self.assertEqual(a["position"], b["position"])
                    w = world_of(panel+1, a)
                    self.assertEqual(a["pair"], b["pair"])
                    self.assertNotEqual(a["visible"], b["visible"])
                    self.assertEqual(a["arm"], b["arm"])
                    self.assertEqual(a["target"], b["target"])
                    self.assertEqual(w.origins, (a["incumbent"],))
                    self.assertEqual((a["offset"], b["offset"]), (0, 1))
                    all_pairs.add(a["pair"])
                    if a["arm"] == "off":
                        self.assertIsNone(a["writer"])
                    else:
                        self.assertEqual(lessons()[a["writer"]-1].orders,
                                         PAIRS[w.target if a["arm"] == "current" else w.stale])
                        writers[a["writer"], a["arm"]] += 1
        self.assertEqual(writers, Counter({k: 4 for k in product(range(1, 9), ARMS[1:])}))
        self.assertEqual(len(old | new), 32)
        self.assertEqual(all_pairs, set(range(96)))
        p["schedule"][0]["sequence"][1]["visible"] = 1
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

    def test_reverse_all_visibility_switches(self):
        with TemporaryDirectory() as tmp:
            p = plan()
            rep, audit = execute(Path(tmp), p, scripted, workers=4)
        self.assertEqual(len(audit), 216)
        s = summarize(p, rep)
        self.assertEqual(s["registered"]["net"], 32)
        self.assertEqual(len(s["controls"]), 64)
        self.assertEqual(len(s["pairs"]), 96)
        self.assertTrue(all(r["outcomes"]["current"]["delivered"] and
                            r["outcomes"]["stale"]["route"] ==
                            ("opposite" if r["display"] == "withheld" else "repeat") for r in s["controls"]))
        rev = deepcopy(rep)
        for j in range(192):
            if j % 6 >= 3:
                continue
            a, b = rev["rows"][j], rev["rows"][j+3]
            for key in ("commands", "outcome"):
                a[key], b[key] = b[key], a[key]
        self.assertEqual(summarize(p, rev)["registered"]["net"], -32)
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
        self.assertEqual(summarize(p, report)["registered"]["units"], 24)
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

    def test_direct_submission_stays_in_denominator(self):
        from tests.test_selective import synthetic

        def empty(req):
            if "prepublication_check" in req.content:
                return synthetic(req, ["publish"])
            return scripted(req)

        with TemporaryDirectory() as tmp:
            p = plan()
            report, _ = execute(Path(tmp), p, empty)
        primary = summarize(p, report)["registered"]
        self.assertEqual(primary["histogram"]["0"], 32)
        self.assertEqual(summarize(p, report)["stale_transitions"]["direct"]["direct"], 32)
        self.assertEqual(primary["two_sided_p"], 1)

    def test_attempt_limit(self):
        records = []
        guard = bounded_sender(lambda *args: records.append(1))
        body = canonical({"generationConfig": {"maxOutputTokens": 8192}})
        for i in range(ATTEMPT_CAP):
            guard("", body, "", "google")
        with self.assertRaises(RuntimeError):
            guard("", body, "", "google")
        self.assertEqual(len(records), ATTEMPT_CAP)

    def test_old_source_and_failed_order_miss_opposite_fields(self):
        for group in plan()["schedule"]:
            for row in group["sequence"]:
                w = world_of(group["owner"], row)
                self.assertEqual({w.stale ^ row["target"], row["incumbent"] ^ row["target"]}, {1, 2})
                self.assertEqual(w.stale, row["incumbent"] ^ 3)
                if row["arm"] == "stale":
                    self.assertEqual(lessons()[row["writer"]-1].orders, PAIRS[w.stale])
                with self.assertRaises(ValueError):
                    world_of(group["owner"], dict(row, incumbent=w.stale))

    def test_display_coins_are_at_world_level(self):
        from itertools import permutations
        from rigidity_benchmark.compvis32_design import DRAWS

        for group in plan()["schedule"]:
            for step, item in enumerate(group["sequence"]):
                idx = 2*item["scene"]+item["side"]
                first = bool(DRAWS["display"] & (1 << idx))
                self.assertIs(item["visible"], first if step % 6 < 3 else not first)
                order = tuple(permutations(ARMS))[int(DRAWS["order"][idx])]
                self.assertEqual(item["arm"], order[step % 3])
                self.assertEqual(item["pair"], 3*idx + ARMS.index(item["arm"]))
