from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, permutations, product
from unittest import TestCase

from rigidity_benchmark.checklist37_design import (
    ARMS, CAP, DRAWS, allowed_slots, assignment, check_plan, plan, verify_checkpoints,
)
from rigidity_benchmark.checklist37_score import contrast, endpoint, summarize
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.split_release import PAIRS


class ChecklistStudy(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.value = plan()
        cls.rows = [r for g in cls.value["schedule"] for r in g["sequence"]]

    def test_no_duplicate_goals_or_slots(self):
        self.assertEqual(len(allowed_slots(self.value)), CAP)
        self.assertEqual(Counter(r["arm"] for r in self.rows), dict.fromkeys(ARMS, 32))
        self.assertEqual(Counter((r["writer"], r["changed"], r["arm"]) for r in self.rows),
                         dict.fromkeys(product(range(1, 17), (True, False), ARMS), 1))

    def test_opposite_goals_share_examples(self):
        grouped = defaultdict(set)
        for r in self.rows:
            grouped[r["writer"]].add((r["width"], tuple(r["examples"]), r["rotation"], r["reference"]))
            self.assertEqual(set(r["examples"]), {r["target"] ^ 1, r["target"] ^ 2})
            self.assertEqual(r["target"] ^ r["reference"], 3*int(r["changed"]))
            self.assertEqual(r["note_owner"], r["writer"] if r["arm"][0] == "O" else None)
            self.assertEqual(r["outlined"], r["arm"][1] == "1")
        self.assertEqual({len(v) for v in grouped.values()}, {1})
        self.assertEqual(Counter((r["width"], r["target"]) for r in self.rows[::4]),
                         dict.fromkeys(product(range(1, 5), range(4)), 2))

    def test_positions_are_independent_given_pair(self):
        got = []
        for seats, a, b in product(combinations(range(4), 2), (0, 1), (0, 1)):
            arms = assignment(seats, a, b)
            got.append(tuple(arms))
            alt = assignment(seats, 1-a, b)
            self.assertEqual([i for i in range(4) if arms[i] != alt[i]], list(seats))
        self.assertEqual(set(got), set(permutations(ARMS)))

    def test_swap_bits_match_frozen_order(self):
        for start in range(0, CAP, 4):
            group = self.rows[start:start+4]
            for prefix in ("F", "O"):
                choice = next(x for x in group if x["arm"][0] == prefix)
                self.assertEqual(choice["outlined"], bool(DRAWS[prefix.lower()+"_swap"] & (1 << (start//4))))

    def test_changed_plan_is_rejected(self):
        for attr in ("outlined", "changed", "writer", "examples", "slot", "width"):
            value = deepcopy(self.value)
            value["schedule"][0]["sequence"][0][attr] = None
            with self.assertRaises(ValueError):
                check_plan(value)
        with self.assertRaises(ValueError):
            summarize(self.value, dict(study=self.value["study"], rows=[]))

    def test_bound_checkpoints(self):
        order = [r["slot"] for r in self.rows]
        locked = dict(inputs={k: "f"*64 for k in order}, roster=self.value["roster_sha256"])
        decisions = [dict(slot=k, request_sha256="f"*64) for k in order]
        cp = {r["slot"]+".json": r for r in self.rows}
        cp["locked.json"] = locked
        self.assertEqual(verify_checkpoints(locked, self.rows, decisions, cp), CAP)
        cp.pop(order[-1]+".json")
        with self.assertRaises(ValueError):
            verify_checkpoints(locked, self.rows, decisions, cp)


class Submitted(TestCase):
    def setUp(self):
        self.graph = EmptyGraph({"w1": ("materialize", 5888, "old")}, PAIRS[0], "both")
        self.addCleanup(self.graph.distance.cache_clear)
        self.reads = ["read w1/0", "read w1/1"]

    def observe(self, cmds):
        outcome = self.graph.evaluate("execute" if cmds else "invalid", cmds)
        return endpoint(outcome, cmds, 0, 3)

    def test_publish_with_no_product(self):
        for cmds in (None, ["publish"], self.reads, self.reads + ["publish"],
                     ["read w1/0", "materialize " + " ".join(PAIRS[3]), "publish"]):
            self.assertEqual(self.observe(cmds)["product"], "absent")

    def test_rejected_products_are_submissions(self):
        for i, args in enumerate(PAIRS):
            commands = self.reads + ["materialize " + " ".join(args)]
            self.assertFalse(self.observe(commands)["submitted"])
            row = self.observe(commands+["publish"])
            self.assertTrue(row["submitted"])
            self.assertEqual(row["absolute"], i)
            self.assertEqual(row["product"], ("old", "other", "other", "delivered")[i])

    def test_binding_precedes_classification(self):
        cmds = self.reads + ["materialize " + " ".join(PAIRS[1]), "publish"]
        outcome = self.graph.evaluate("execute", cmds)
        outcome["submitted"] = None
        with self.assertRaises(ValueError):
            endpoint(outcome, cmds, 0, 3)

    def test_exact_primary(self):
        self.assertEqual(contrast([0]*32)["two_sided_p"], 1)
        self.assertEqual(contrast([1]*32)["extreme"], 2)
        for a, b in ((6, 0), (7, 1), (4, 4), (1, 5)):
            stats = contrast([1]*a+[-1]*b+[0]*(32-a-b))
            tail = sum(abs(sum(y)) >= abs(a-b) for y in product((-1, 1), repeat=a+b))
            self.assertEqual(stats["extreme"], tail << (32-a-b))
            self.assertEqual(stats["rate"], (a-b)/32)
        for bad in ([1]*31, [True]*32, [2]*32):
            with self.assertRaises(ValueError):
                contrast(bad)
