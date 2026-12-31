"""Offline guards for one precommitted Gemini placement experiment."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical, digest
from rigidity_benchmark import placement75_design as d
from rigidity_benchmark import placement75_score as s
from rigidity_benchmark import placement75_trial as t
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.price44_request import ORDERS
from rigidity_benchmark.rollup_scope_pairs import Decision
from rigidity_benchmark.runner import Reply


def fixture(req, missing_note=None):
    if req.memory:
        name, args = "save_workflow", dict(workflow="Check the current order.")
    else:
        fees = d.scene.feasible(req.content["job"])
        bits = min(fees, key=fees.get)
        args = dict(zip("ABCDEFG", [ORDERS[int(b)] for b in bits], strict=True))
        name = "publish_rollup"
    content = dict(parts=[dict(functionCall=dict(name=name, args=args))])
    raw = canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                         responseId=req.slot, modelVersion=req.model))
    value = req.decode_response(req.kind, raw)
    if json.loads(value["response"]) != args:
        raise ValueError("Native parser did not return the fixture")
    status, text = "completed", value["response"]
    if missing_note == req.slot:
        if not req.memory:
            raise ValueError("Only simulate missing writing")
        status, text = "blocked", None
    attempts = (dict(status=status, usage=dict(input_tokens=None, output_tokens=None,
                                               reasoning_tokens=None)),)
    return Reply(req.model, status, text, attempts, req.slot, None)


def balanced():
    return [{k: Decision("other" if k[0] == "changed" else "old", 22)
             for k in d.CELLS} for _ in range(d.N)]


class Allocation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = "a"*64
        cls.plan = d.candidate(cls.seed, [], synthetic=True)

    def test_frozen_geometry_and_balance(self):
        plan = json.loads(canonical(self.plan))
        self.assertEqual(d.qualify(plan, self.seed, [], synthetic=True), digest(canonical(plan)))
        self.assertEqual(len(d.exclusions(plan["groups"])), 768)
        self.assertEqual(sum(g["pick"] for g in plan["groups"]), 128)
        self.assertEqual(len(d.slots(plan)), 2816)
        g = plan["groups"][0]
        self.assertNotIn(g["amounts"], d.choices({d.fingerprint(g["amounts"][::-1])}))
        g["pick"] = 1 - g["pick"]
        self.assertRaises(ValueError, d.qualify, plan, self.seed, [], synthetic=True)

    def test_move_across_both_arms(self):
        g = self.plan["groups"][0]
        hist = t.learn(g, d.MODEL, fixture, [])
        for price in d.PRICES:
            cells = d.build_cells(g, hist, price)
            for arm in d.ARMS:
                early, near = (cells[arm, pos] for pos in d.POSITIONS)
                copy = early["historical_facts"].pop()
                self.assertEqual(copy, near["saved_experience"].pop(0))
                self.assertNotIn("actions", copy["copy_of_past_job"])
                self.assertEqual(early, near)
                self.assertEqual(early["saved_experience"], [{"material": hist["notes"][arm]}])

    def test_ineligible_leaves_all_eight_positions_empty(self):
        lost = self.plan["groups"][0]
        missing = lost["writing"]["procedure"]
        with TemporaryDirectory() as temp:
            report = t.run(Path(temp), self.plan, lambda r: fixture(r, missing))
            outcome = s.score(self.plan, report)
            self.assertEqual(outcome["primary"]["missing"], 1)
            self.assertEqual(outcome["coverage"]["written"], 255)
            self.assertEqual(outcome["usage"]["test"]["input_tokens_unreported"], 2040)
            self.assertEqual(len(report["audit"]), d.LOGICAL-8)
            self.assertFalse(outcome["supported"])
            self.assertFalse({r["slot"] for r in lost["sequence"]} & {r["slot"] for r in report["rows"]})
            report["rows"][0]["owner"] = 1
            self.assertRaises(ValueError, s.score, self.plan, report)

    def test_transport_requires_fresh_locked_draw_and_reserves_first_attempts(self):
        draw = dict(seed=self.seed, excluded=[])
        plan = d.candidate(**draw, synthetic=False)
        pin = digest(canonical(plan))
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "rpc"
            options = dict(routes={"google": None}, keys={"google": None}, draw=draw, pin=pin)
            self.assertRaises(ValueError, t.Transport, folder, self.plan, **options)
            self.assertFalse(folder.exists())
            client = t.Transport(folder, plan, **options)
            self.assertRaises(ValueError, t.Transport, folder, plan, **options)
            self.assertIsNone(client.retry_after({"error": "network"}, {}, 1))
            self.assertIsNone(client.retry_after({"error": "http", "status": 400}, {}, 1))
            client.spent = d.PHYSICAL-d.LOGICAL
            client._wait("google", 0, client.clock())
            self.assertRaises(InfrastructurePause, client._wait, "google", 0, client.clock())
            client.completed = 1
            client._wait("google", 0, client.clock())
            client.completed, client.spent = d.LOGICAL, d.PHYSICAL
            self.assertRaises(InfrastructurePause, client._wait, "google", 0, client.clock())


class Contrast(unittest.TestCase):
    def test_same_savings_can_be_ordinary_reuse(self):
        rows = balanced()
        for p in rows[:30]:
            p["changed", "procedure", "early"] = Decision("old", 34)
        a = s.evaluate(rows)
        self.assertTrue(a["supported"])
        self.assertEqual(a["primary"]["positive"], 30)
        self.assertEqual(a["changed"]["joint_four"]["self_saving"], 360)
        for p in rows[:30]:
            p["changed", "facts", "early"] = Decision("old", 34)
        b = s.evaluate(rows)
        self.assertEqual(b["primary"]["tied"], d.N)
        self.assertFalse(b["supported"])

    def test_fact_deterioration_alone(self):
        rows = balanced()
        for p in rows[:30]:
            p["changed", "facts", "near"] = Decision("old", 34)
        out = s.evaluate(rows)
        self.assertTrue(out["gates"]["direction"])
        self.assertFalse(out["gates"]["facts_not_worse"])
        self.assertFalse(out["gates"]["self_gain"])
        self.assertFalse(out["supported"])

    def test_facts_loss_on_common_jobs_cannot_hide_behind_new_deliveries(self):
        rows = balanced()
        for p in rows[:25]:
            p["changed", "procedure", "early"] = Decision("old", 34)
        rows[0]["changed", "facts", "near"] = Decision("old", 34)
        rows[1]["changed", "facts", "early"] = Decision("absent", 0)
        out = s.evaluate(rows)
        self.assertEqual(out["changed"]["move_early_to_near"]["facts"]["optimal_gain"], 0)
        self.assertFalse(out["gates"]["facts_not_worse"])
        self.assertFalse(out["supported"])

    def test_rejected_is_not_a_success_and_unchanged_price_loss_blocks(self):
        rows = balanced()
        for p in rows[:24]:
            p["changed", "procedure", "early"] = Decision("old", 34)
        for p in rows[24:30]:
            p["stable", "procedure", "near"] = Decision("rejected", 22)
        a = s.evaluate(rows)
        self.assertEqual(a["stable"]["arms"]["procedure"]["near"]["optimal"], 250)
        self.assertFalse(a["gates"]["unchanged_prices"])
        self.assertFalse(a["supported"])
        rows[-1]["changed", "procedure", "near"] = Decision("unknown", None)
        self.assertRaises(ValueError, s.evaluate, rows)

    def test_incomplete_history_cannot_improve_evidence(self):
        rows = balanced()
        for p in rows[:16]:
            p["changed", "procedure", "early"] = Decision("old", 34)
        rows[-2:] = [None, None]
        out = s.evaluate(rows)
        self.assertEqual(out["primary"]["bounds"], [12/256, 20/256])
        self.assertFalse(out["supported"])
        self.assertGreater(out["primary"]["adverse_sign_p"], out["primary"]["complete_sign_p"])
        self.assertEqual(s.interaction([1, -2, 2]+[0]*252, 1)["adverse_sign_p"], 1.)
        self.assertEqual(s.tail(6, 0), .03125)
