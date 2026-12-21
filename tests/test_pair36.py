import json
from collections import Counter
from copy import deepcopy
from random import Random
from unittest import TestCase

from rigidity_benchmark.common34_score import lost
from rigidity_benchmark.competing_score import randomization
from rigidity_benchmark.pair36_design import (
    ATTEMPT_CAP, CAP, DRAWS, VIEWS, allowed_slots, bounded_sender, check_plan,
    order, plan, sources, templates, verify_checkpoints,
)
from rigidity_benchmark.pair36_score import summarize
from rigidity_benchmark.pair36_trial import display, excerpt
from rigidity_benchmark.split_release import CONTRACTS, PAIRS, STREAMS


class Complementary(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        cls.blocks = cls.plan["schedule"]
        cls.items = [r for g in cls.blocks for r in g["sequence"]]
        cls.starts = cls.items[::4]

    def test_inventory(self):
        self.assertEqual(len(allowed_slots(self.plan)), CAP)
        self.assertEqual(Counter(r["target"] for r in self.starts), {i: 8 for i in range(4)})
        for n, g in enumerate(self.blocks):
            donor = self.blocks[(n+1) % 4]
            self.assertEqual(donor["owner"], g["donor"])
            self.assertFalse(set(g["sources"]) & set(donor["sources"]))

    def test_positions(self):
        self.assertEqual(len(set(templates())), 90)
        for key in ("target", "width", "scene"):
            cells = Counter((r[key], r["first_example"]) for r in self.starts)
            self.assertEqual(set(cells.values()), {1 if key == "scene" else 4})
        for i, r in enumerate(self.starts):
            self.assertEqual({a["arm"] for a in self.items[4*i:4*i+4]}, set(VIEWS))
            self.assertEqual({a["first_example"] for a in self.items[4*i:4*i+4]}, {r["first_example"]})

    def test_only_exchange_competitors(self):
        for i in range(32):
            x = order(i, Random(i), DRAWS["swap"])
            y = order(i, Random(i), DRAWS["swap"] ^ (1 << i))
            self.assertEqual(x.index("fixed_history"), y.index("fixed_history"))
            self.assertEqual(x.index("matched"), y.index("matched"))
            self.assertEqual(x.index("east"), y.index("west"))

    def test_evidence_requires_composition(self):
        for row in self.starts:
            a, b = display(row, PAIRS)
            goal = PAIRS[row["target"]]
            self.assertNotIn(goal, (a, b))
            self.assertEqual([int(i == k)+int(j == k) for i, j, k in zip(a, b, goal)], [1, 1])
            self.assertEqual(a, PAIRS[sources(row["target"])[row["first_example"]]])

    def test_only_witnessed_final_step(self):
        past = dict(observed_catalog=dict(current_view_contract={s: CONTRACTS[t] for s, t in zip(STREAMS, PAIRS[3])}),
                    outcome="delivered", events=[dict(status="materialized", action=["materialize", *PAIRS[0]]),
                                                 dict(status="reset"), dict(status="materialized", action=["materialize", *PAIRS[3]]),
                                                 dict(status="published", action=["publish"])])
        bad = dict(past, outcome="rejected")
        self.assertEqual(excerpt([bad, past])["final_action"][1:], list(PAIRS[3]))
        with self.assertRaises(ValueError):
            excerpt([bad, bad])
        past["events"][-2]["action"][1:] = PAIRS[0]
        with self.assertRaises(ValueError):
            excerpt([past, bad])

    def test_copy_either_example_uninformative(self):
        for flip in (0, 1):
            values = []
            for row in self.starts:
                actual = display(row, range(4))[flip]
                values.append(lost(row["target"], True, actual, actual))
            self.assertEqual(randomization(values)["two_sided_p"], 1)

    def test_reference_gate_and_sign(self):
        for value in range(4):
            e, w = value ^ 2, value ^ 1
            self.assertEqual(lost(value, False, e, w), 0)
            self.assertEqual(lost(value, True, e, w), 2)
            self.assertEqual(lost(value, True, w, e), -2)
            self.assertEqual(lost(value, True, None, w), 1)
            self.assertEqual(lost(value, True, None, value), 0)
        self.assertEqual(randomization([2]*6+[0]*26)["two_sided_p"], 2/64)

    def test_invalid_roster(self):
        x = deepcopy(self.plan)
        x["schedule"][1]["donor"] = 2
        with self.assertRaises(ValueError):
            check_plan(x)
        with self.assertRaises(ValueError):
            summarize(self.plan, {"study": self.plan["study"], "rows": []})

    def test_account_for_every_send(self):
        send = bounded_sender(lambda *args: True)
        b = json.dumps({"generationConfig": {"maxOutputTokens": 8192}}).encode()
        with self.assertRaises(ValueError):
            send(None, b, None, "other")
        for _ in range(ATTEMPT_CAP):
            self.assertTrue(send(None, b, None, "google"))
        with self.assertRaises(RuntimeError):
            send(None, b, None, "google")

    def test_evaluation_only_checkpoints(self):
        names = list(allowed_slots(self.plan))
        hashes = {name: f"{i:064x}" for i, name in enumerate(names)}
        locked = dict(inputs=hashes, roster=self.plan["roster_sha256"])
        rows = [dict(slot=k) for k in names]
        calls = [dict(slot=k, request_sha256=v) for k, v in hashes.items()]
        files = {k+".json": deepcopy(r) for k, r in zip(names, rows)}
        files["locked.json"] = deepcopy(locked)
        self.assertEqual(verify_checkpoints(locked, rows, calls, files), 128)
        for extra in ({"old.json": {}}, {names[0]+".json": {}}, {"locked.json": {}}):
            with self.assertRaises(ValueError):
                verify_checkpoints(locked, rows, calls, {**files, **extra})
        with self.assertRaises(ValueError):
            verify_checkpoints(locked, rows[::-1], calls, files)
        with self.assertRaises(ValueError):
            verify_checkpoints(locked, rows, calls[1:], files)
