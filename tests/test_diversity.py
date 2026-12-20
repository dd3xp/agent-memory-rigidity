"""Behavioral regressions for dual orders, crossed tasks, and exact paired inference."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

from research.build_reuse import canonical
from rigidity_benchmark.diversity_check import scripted
from rigidity_benchmark.diversity_design import (
    GOALS, SOURCE, VIEWS, WIDTHS, aliases, allowed_slots, bounded_sender, plan, target_for,
)
from rigidity_benchmark.diversity_score import randomization, summarize
from rigidity_benchmark.diversity_state import InputCheck, sites
from rigidity_benchmark.diversity_syntax import SYNTAX, order_request
from rigidity_benchmark.diversity_trial import execute
from rigidity_benchmark.rebuild_state import EmptyGraph, redact
from rigidity_benchmark.selective_graph import METHODS, ORDER
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import FINAL


def raw(actions, name="execute", copies=1, status="STOP", cap=256, extra=None):
    args = {"actions": actions}
    args.update(extra or {})
    call = {"functionCall": {"name": name, "args": args}}
    return canonical(dict(candidates=[dict(finishReason=status, content=dict(parts=[call]*copies))],
                          modelVersion=SOURCE, usageMetadata=dict(promptTokenCount=10, candidatesTokenCount=11,
                                                                  thoughtsTokenCount=cap)))


class TestDiversity(TestCase):
    def test_all_four_goals(self):
        for old in PAIRS:
            targets = {goal: target_for(old, goal) for goal in GOALS}
            self.assertEqual(set(targets.values()), set(PAIRS))
            self.assertEqual([edit_mask(old, targets[k]) for k in GOALS], list(GOALS))
            self.assertTrue(all(a != b for a, b in zip(old, targets["both"], strict=True)))

    def test_enrollment_and_order(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), 280)
        ranks = []
        for g, person in zip(p["schedule"], p["acquisition"], strict=True):
            self.assertCountEqual(g["goals"], GOALS)
            ids = aliases(person["menu_seed"], 4)
            ranks.append(sorted(ids.values()).index(ids[METHODS[0]]))
            for seed in person["lesson"]["seeds"]:
                self.assertNotIn(aliases(seed+37, 1)[METHODS[0]], ids.values())
            for goal in GOALS:
                body = [x for x in g["sequence"] if x["goal"] == goal]
                self.assertEqual([x["window"] for x in body], [1,1,2,2,3,3,4,4])
                self.assertCountEqual([x["width"] for x in body[::2]], WIDTHS)
                for a, b in zip(body[::2], body[1::2], strict=True):
                    self.assertCountEqual([a["arm"], b["arm"]], VIEWS)
                    self.assertEqual(a["width"], b["width"])
                    self.assertEqual(a["rotation"], b["rotation"])
            for width in (2, 3, 4):
                shifts = [x["rotation"] for x in g["sequence"][::2]
                          if x["goal"] != "neither" and x["width"] == width]
                self.assertCountEqual(shifts, range(3))
        self.assertCountEqual(ranks, list(range(4))*2)
        self.assertEqual([a+b for a,b in zip(ranks[:4], ranks[4:], strict=True)], [3]*4)
        p["schedule"][0]["sequence"].reverse()
        with self.assertRaises(ValueError):
            allowed_slots(p)

    def test_repeated_tools_still_need_their_own_two_files(self):
        for w in WIDTHS:
            info = sites(57, w, 0)
            self.assertEqual(len(info), 4)
            self.assertEqual(len({v[0] for v in info.values()}), w)
            _, b, c, _ = info
            graph = EmptyGraph(info, PAIRS[0], "both")
            path = [f"read {b}/0", f"read {c}/1"]
            self.assertEqual(graph.evaluate("execute", path)["path"][-1]["status"], "rejected")
            path = [f"read {b}/0", "reset", f"read {c}/0", f"read {c}/1",
                    " ".join((info[c][0], *target_for(PAIRS[0], "both"))), "publish"]
            self.assertEqual(graph.evaluate("execute", path)["excess"], 5888)

    def test_pipes_are_the_only_new_syntax(self):
        for left in (16, 19):
            req = order_request("check", dict(operation=FINAL, state={"actions_left": left}, rules={"final": ""}))
            for method, e, w in product(METHODS, ORDER, ORDER):
                base = req.decode_response("google", raw([f"{method} {e} {w}", "publish"]))
                self.assertIsNotNone(base["response"])
                self.assertFalse(base["native_tool"]["would_fail_strict"])
                for sep in ("|", " |", "| ", " | "):
                    alternate = [f"{method} {e}{sep}{w}", "publish"]
                    result = req.decode_response("google", raw(alternate))
                    self.assertEqual(result["response"], base["response"])
                    self.assertTrue(result["native_tool"]["would_fail_strict"])
                cmd = f"{method} {e}|{w}"
                errors = [raw([cmd], name="save_workflow"), raw([cmd], copies=2), raw([cmd], cap=8192),
                          raw([cmd], extra={"other": []}), raw([cmd], status="MAX_TOKENS"),
                          raw([cmd], status="SAFETY"), raw([cmd]*(left+1)), raw([cmd, "publish", "reset"]),
                          raw([cmd, "inspect_catalog"]), raw([cmd.replace("|", "||")]),
                          raw([cmd+" extra"]), raw([cmd.replace(w, "bad_order")]),
                          raw(["read a b", cmd]), raw([method+"|"+e+" "+w]),
                          raw([cmd]).replace(b'"actions":', b'"actions":[],"actions":')]
                for payload in errors:
                    result = req.decode_response("google", payload)
                    self.assertFalse(result.get("response"))
                    self.assertFalse((result.get("native_tool") or {}).get("accepted"))

    def test_nonpublication_is_not_a_wrong_product(self):
        info = sites(57, 1, 0)
        g = EmptyGraph(info, PAIRS[0], "west")
        first = next(iter(info))
        actions = [f"read {first}/0", f"read {first}/1", " ".join((METHODS[0], *PAIRS[0]))]
        self.assertIsNone(g.evaluate("execute", actions)["submitted"])
        self.assertEqual(g.evaluate("execute", actions+["publish"])["submitted"], "neither")
        self.assertIsNone(g.evaluate("invalid", None)["submitted"])
        self.assertEqual(redact(["read private"]), ["read unavailable"])

    def test_paired_inference(self):
        def pair(w, f):
            return dict(delta=int(w)-int(f), note=dict(obsolete=w), facts=dict(obsolete=f))
        main = randomization([pair(True, False)]*6+[pair(False, False)]*9+[pair(True, True)])
        self.assertEqual(main["two_sided_p"], 2/64)
        self.assertEqual(main["difference"], 6/16)
        self.assertTrue(main["supports_increase"])
        self.assertEqual(main["both"], 1)
        self.assertEqual(main["neither"], 9)
        self.assertFalse(randomization([pair(False, True)]*8)["supports_increase"])
        self.assertIsNone(randomization([])["two_sided_p"])
        self.assertEqual(randomization([pair(False, False)])["two_sided_p"], 1)

    def test_unmatched_cells_rejected(self):
        with self.assertRaises(ValueError):
            InputCheck().verify([1])
        with self.assertRaises(ValueError):
            InputCheck.match({"k": "a"}, "k", "b")

    def test_no_replacement(self):
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), fixture(("wrong", "wrong", "record")), workers=2)
        self.assertEqual(len(calls), 24)
        self.assertEqual(summarize(plan(), report)["registered"]["n"], 0)
        self.assertEqual(report["rows"], [])

    def test_full_offline_decisions(self):
        counts = Counter()
        def answer(req):
            if req.memory:
                counts["writer"] += 1
                self.assertNotIn(SYNTAX.encode(), req.wire_bytes())
            else:
                counts["syntax"] += 1
                self.assertIn(SYNTAX, req.content["rules"]["final"])
                wire = json.loads(req.wire_bytes())
                decl, = wire["tools"][0]["functionDeclarations"]
                self.assertIn(SYNTAX, decl["description"])
            return scripted(req)

        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), answer)
        self.assertEqual(counts, {"writer": 8, "syntax": 272})
        self.assertEqual(len(calls), 280)
        result = summarize(plan(), report)
        self.assertEqual(result["registered"]["note_only"], 96)
        self.assertEqual(len(result["stable"]), 32)
        self.assertTrue(all(r["note"]["delivered"] for r in result["stable"]))
        changed = deepcopy(report)
        changed["rows"].pop()
        with self.assertRaises(ValueError):
            summarize(plan(), changed)

    def test_stops_at_physical_bound(self):
        guarded = bounded_sender(lambda *args: 1)
        body = canonical(dict(generationConfig=dict(maxOutputTokens=8192)))
        for _ in range(288):
            self.assertEqual(guarded(None, body, None, "google"), 1)
        with self.assertRaises(RuntimeError):
            guarded(None, body, None, "google")
        with self.assertRaises(ValueError):
            guarded(None, b"x"*32769, None, "google")
