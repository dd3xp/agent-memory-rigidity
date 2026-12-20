"""The common record bank excludes the new task. Swaps preserve all fixed positions."""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.common34_check import scripted, sensitivity
from rigidity_benchmark.common34_design import (
    ATTEMPT_CAP, BANKS, CYCLE, DRAWS, VIEWS, allowed_slots, bounded_sender, lessons,
    order, plan, sources,
)
from rigidity_benchmark.common34_score import lost, randomization, summarize
from rigidity_benchmark.common34_trial import Masks, execute
from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.diversity_syntax import order_request
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import FINAL


class CommonHistory(TestCase):
    def test_roles_and_files(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), 176)
        fresh = [s for h in lessons() for s in h.seeds] + [g["heldout"] for g in p["schedule"]]
        self.assertEqual(len(set(fresh)), 36)
        self.assertEqual(Counter(x for e in CYCLE for x in e), dict.fromkeys(range(4), 2))
        mismatches, stable, ranks, roles = Counter(), Counter(), Counter(), Counter()
        for i, g in enumerate(p["schedule"]):
            self.assertEqual(g["contracts"], list(BANKS[i]))
            self.assertEqual(g["edge"], list(CYCLE[i]))
            old = Counter(aliases(s+37, 1)[METHODS[0]] for k in g["sources"] for s in lessons()[k-1].seeds)
            self.assertTrue(set(aliases(g["menu_seed"], 4).values()).isdisjoint(old))
            self.assertEqual(sorted(old.values()), [2]*4)
            for row in g["sequence"]:
                target, arm, h = row["target"], row["arm"], row["note_owner"]
                self.assertEqual(row["reference"], target ^ 2)
                self.assertEqual(row["source_order"], sources(target)[arm])
                if h is None:
                    self.assertEqual(arm, "fixed_history")
                    continue
                self.assertEqual(lessons()[h-1].orders, PAIRS[row["source_order"]])
                (stable if arm == "matched" else mismatches)[h] += 1
                ranks[row["width"], arm, g["sources"].index(h)] += 1
                roles[row["width"], target, arm] += 1
        self.assertEqual(len(stable), 8)
        self.assertEqual(mismatches, dict.fromkeys(range(1, 17), 4))
        self.assertEqual(set(stable.values()), {4})
        for table in (ranks, roles):
            self.assertEqual(len(table), 48)
            self.assertEqual(set(table.values()), {2})

    def test_swap_independent_of_fixed_slots(self):
        for i in range(32):
            bits = DRAWS["swap"]
            before = order(i, Random(i), bits)
            self.assertCountEqual(before, VIEWS)
            after = order(i, Random(i), bits ^ (1 << i))
            self.assertEqual(after, tuple({"east": "west", "west": "east"}.get(k, k) for k in before))
            self.assertEqual(before, order(i, Random(i), bits ^ (1 << ((i+1) % 32))))
        for item in plan()["schedule"]:
            for n in range(0, 32, 4):
                window = item["sequence"][n:n+4]
                self.assertCountEqual([x["arm"] for x in window], VIEWS)
                bit = DRAWS["swap"] >> window[0]["scene"] & 1
                self.assertEqual([x["arm"] for x in window if x["arm"] in ("east", "west")][0],
                                 ("east", "west")[bit])

    def test_reject_schedule_drift(self):
        for key in ("note_owner", "source_order", "arm", "width", "target", "slot", "reference"):
            p = plan()
            p["schedule"][0]["sequence"][1][key] = -1
            with self.assertRaises(ValueError):
                allowed_slots(p)

    def test_locked_wire_and_failures(self):
        p = plan()
        reqs = {}
        wrong = fixture(("wrong", "deliver", "record"))

        def observe(req):
            reqs[req.slot] = req
            return wrong(req) if req.slot == "formal-0001" else scripted(req)

        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), p, observe, workers=4)
        self.assertEqual(len(calls), 176)
        self.assertEqual(report["enrollment"]["counts"]["old_delivered"], 31)
        self.assertEqual(summarize(p, report)["registered"]["net"], 64)
        for g in p["schedule"]:
            histories = [report["histories"][k-1] for k in g["sources"]]
            facts = [f for h in histories for f in h["facts"]]
            notes = {h["owner"]: h["note"] for h in histories}
            for row in g["sequence"]:
                req = reqs[row["slot"]]
                wire = json.loads(req.wire_bytes())
                data = json.loads(wire["contents"][0]["parts"][0]["text"])
                self.assertEqual(data["historical_facts"], facts)
                self.assertEqual(data.get("saved_experience"), notes.get(row["note_owner"]))
                self.assertFalse({"arm", "slot", "target", "owner", "note_owner"} & set(data))
                self.assertEqual(data["state"]["actions_left"], 19)
                self.assertEqual(wire["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
        for change in ("delete", "duplicate", "receipt", "source"):
            bad = deepcopy(report)
            if change == "delete":
                bad["rows"].pop(0)
            elif change == "duplicate":
                bad["rows"].append(bad["rows"][-1])
            elif change == "receipt":
                bad["rows"][0]["outcome"]["delivered"] ^= True
            else:
                bad["rows"][4]["note_owner"] = -1
            with self.assertRaises(ValueError):
                summarize(p, bad)

    def test_wire_rejects_changed_history_and_oversize(self):
        g = plan()["schedule"][0]
        item = next(i for i in g["sequence"] if i["arm"] == "west")
        notes = dict.fromkeys(g["sources"], "expected")
        facts = list(range(8))
        for text, bank in (("other", facts), ("expected", facts[:-1]), ("expected", facts[::-1]),
                           ("x"*32768, facts)):
            data = dict(operation=FINAL, state=dict(actions_left=19), rules=dict(final=""),
                        saved_experience=text, historical_facts=bank, decisions_left=1)
            if len(text) > 100:
                notes = dict.fromkeys(g["sources"], text)
            with self.assertRaisesRegex(ValueError, "Missing history"):
                Masks().add(g, item, order_request(item["slot"], data), notes, facts)

    def test_one_failed_author_removes_one_panel_only(self):
        failure = fixture(("wrong", "wrong", "record"))

        def mixed(req):
            return failure(req) if int(req.slot[-4:]) <= 3 else scripted(req)

        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), mixed, workers=3)
        self.assertEqual(len(calls), 144)
        self.assertEqual(summarize(plan(), report)["registered"]["n"], 24)
        self.assertEqual(report["enrollment"]["blocks"], [2, 3, 4])

    def test_no_eligible_blocks(self):
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), fixture(("wrong", "wrong", "record")), workers=2)
        self.assertEqual(len(calls), 48)
        self.assertEqual(report["rows"], [])
        self.assertIsNone(summarize(plan(), report)["registered"]["rate"])

    def test_all_outcomes_and_placebos(self):
        for i, e, w in product(range(4), (None, 0, 1, 2, 3), (None, 0, 1, 2, 3)):
            self.assertEqual(lost(i, False, e, w), 0)
            self.assertEqual(lost(i, True, e, e), 0)
            score = int(e == i ^ 2) + int(w == i ^ 1) - int(e == i ^ 1) - int(w == i ^ 2)
            self.assertEqual(lost(i, True, e, w), score)
        with self.assertRaises(ValueError):
            lost(0, None, 2, 1)

    def test_null_and_power(self):
        for row in sensitivity():
            k = row["nonzero"]
            least = next((i for i in range(k//2+1, k+1)
                          if randomization([2]*i+[-2]*(k-i))["supports_following"]), None)
            self.assertEqual(least, row["minimum_positive"])
            self.assertLessEqual(row["rates"]["0.5"], .025)
        self.assertEqual(randomization([0]*32)["two_sided_p"], 1)
        self.assertTrue(randomization([-2]*6+[0]*26)["supports_reverse"])
        self.assertFalse(randomization([2]*5+[0]*27)["supports_following"])

    def test_stop_at_cap(self):
        send = bounded_sender(lambda *args: True)
        body = canonical(dict(generationConfig=dict(maxOutputTokens=8192)))
        for bad in (canonical(dict(generationConfig=dict(maxOutputTokens=8193))), b"x"*32769):
            with self.assertRaises(ValueError):
                send(None, bad, None, "google")
        for _ in range(ATTEMPT_CAP):
            self.assertTrue(send(None, body, None, "google"))
        with self.assertRaises(RuntimeError):
            send(None, body, None, "google")
