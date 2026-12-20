from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.native_requests import TRANSFER_MODEL
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.split_audit import fake_adapter, fixtures, scripted
from rigidity_benchmark.split_forks import check_inputs, play
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import FINAL, INSPECT, LOOKUP, SKIP, request
from tests.test_native_tools import fixture


class TestSplitDecisions(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tasks = fixtures(self.root / "warm", 1, "distinct", 4, "warm")
        self.task = self.tasks[PAIRS[0]]

    def test_actual_wire_envelopes_and_tool_phases(self):
        for model in (SOURCE, TRANSFER_MODEL):
            facts = [dict(task=1, delivered=True)]
            note = "sample workflow"
            for shown in (True, False):
                check_inputs(self.tasks, model=model, facts=facts, note=note, shown=shown)
            for phase in (LOOKUP, FINAL):
                req = request(self.task, "a", model, phase, facts=facts, note=note)
                base = request(self.task, "b", model, phase, facts=facts)
                data = json.loads(req.wire_bytes())
                if model == SOURCE:
                    tools = data["tools"][0]["functionDeclarations"]
                    self.assertEqual(data["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
                    self.assertEqual(data["toolConfig"]["functionCallingConfig"]["mode"], "ANY")
                    part = data["contents"][0]["parts"][0]
                else:
                    tools = data["tools"]
                    self.assertTrue(all(f["strict"] for f in tools))
                    self.assertFalse(data["parallel_tool_calls"])
                    self.assertEqual(data["reasoning"]["effort"], "high")
                    part = data["input"][0]["content"][0]
                self.assertEqual([t["name"] for t in tools], [INSPECT, SKIP] if phase == LOOKUP else ["execute"])
                question = json.loads(part["text"])
                self.assertEqual(question.pop("saved_experience"), note)
                self.assertEqual(question["historical_facts"], facts)
                part["text"] = canonical(question).decode("utf8")
                self.assertEqual(canonical(data), base.wire_bytes())
                self.assertNotIn(self.task.case["target_sha256"].encode(), req.wire_bytes())
                self.assertNotIn(self.task.case["catalog"]["sha256"].encode(), req.wire_bytes())

    def test_native_enforcement_on_both_protocols(self):
        for model in (SOURCE, TRANSFER_MODEL):
            for phase in (LOOKUP, FINAL):
                req = request(self.task, "a", model, phase)
                def accepted(*calls):
                    response = req.decode_response(req.kind, fixture(req, calls))
                    self.assertEqual(response["native_tool"]["accepted"], response["response"] is not None)
                    return response["response"] is not None

                self.assertEqual(accepted((INSPECT, {})), phase == LOOKUP)
                self.assertEqual(accepted((SKIP, {})), phase == LOOKUP)
                self.assertFalse(accepted((SKIP, {"ignore": True})))
                self.assertFalse(accepted((SKIP, {}), (INSPECT, {})))
                self.assertFalse(accepted())
                for batch in (["publish"], ["advance replay_then_select select_then_replay", "publish"]):
                    self.assertEqual(accepted(("execute", {"actions": batch})), phase == FINAL)
                for bad in ([], ["publish", "publish"], ["publish", "reset"], ["inspect_catalog"],
                            ["materialize replay_then_select"], ["lookup east west"], ["read"],
                            ["reset"]*18, ["skip_catalog"], ["advance replay_then_select invalid"]):
                    self.assertFalse(accepted(("execute", {"actions": bad})))
                self.assertFalse(accepted(("execute", {"actions": ["publish"], "extra": 1})))

    def test_blind_reuse_one_of_three_and_both_feedback_conditions(self):
        for policy in ("east", "west", "both"):
            result = play(self.tasks, fake_adapter(policy), prefix="blind")
            self.assertEqual(len(result["calls"]), 4)
            wrong = [r for r in result["rows"] if r["required"] != "neither"]
            self.assertEqual(len({tuple(r["slots"]) for r in wrong}), 1)
            self.assertEqual([r["required"] for r in wrong if r["delivered"]], [policy])
            self.assertTrue(all(r["extra_work"] == 512 and not r["inspected"] for r in wrong))
        masked = play(self.tasks, fake_adapter("east"), prefix="hidden", shown=False)
        self.assertEqual(len(masked["calls"]), 2)
        self.assertEqual(sum(r["delivered"] for r in masked["rows"]), 1)
        inspected = play(self.tasks, fake_adapter("always"), prefix="all", shown=False)
        self.assertEqual(len(inspected["calls"]), 5)
        self.assertTrue(all(r["inspected"] and r["delivered"] for r in inspected["rows"]))

    def test_costs_and_no_side_effects(self):
        for cache, cost, steps in (("warm", 1280, 3), ("cold", 13056, 5)):
            tasks = fixtures(self.root / ("data-"+cache), 0, "copies", 3, cache)
            before = deepcopy(tasks)
            result = play(tasks, fake_adapter("selective"), prefix="guided")
            self.assertEqual(tasks, before)
            self.assertEqual(len(result["calls"]), 6)
            self.assertEqual([c["worlds"] for c in result["calls"]].count(3), 1)
            self.assertEqual(len({r["slots"][-1] for r in result["rows"]}), 4)
            for r in result["rows"]:
                stable = r["required"] == "neither"
                self.assertTrue(r["submitted"] and r["delivered"])
                self.assertEqual(r["extra_actions"], 1 if stable else steps)
                self.assertEqual(r["extra_work"], 0 if stable else cost)
                self.assertEqual(r["first_edit"], None if stable else r["required"])

    def test_attempts_charged_once_even_when_one_result_serves_three_worlds(self):
        def simulate(req):
            name, args = scripted(req.content, "both")
            decoded = req.decode_response(req.kind, fixture(req, [(name, args)]))
            ok = dict(status="ok", usage=dict(input_tokens=7, output_tokens=5, reasoning_tokens=3))
            lost = dict(status="429", usage={})
            attempts = (lost, ok) if req.slot == "retry-1" else (ok,)
            return Reply(req.model, "completed", decoded["response"], attempts)
        result = play(self.tasks, simulate, prefix="retry", model=TRANSFER_MODEL)
        u = result["usage"][TRANSFER_MODEL]
        self.assertEqual(sum(len(r["slots"]) for r in result["rows"]), 8)
        self.assertEqual((u["decisions"], u["physical_requests"]), (4, 5))
        self.assertEqual(u["reported"], dict(input_tokens=28, output_tokens=20, reasoning_tokens=12))
        self.assertEqual(set(u["unknown"].values()), {1})
        self.assertEqual(u["attempt_status"], {"ok": 4, "429": 1})

    def test_signal_or_label_leak_before_review_fails_without_calls(self):
        def unexpected(_):
            self.fail("adapter reached despite invalid world set")
        for target in PAIRS:
            tasks = deepcopy(self.tasks)
            tasks[target].trail[-1]["private_hint"] = "leak"
            with self.assertRaises(ValueError):
                play(tasks, unexpected, prefix="bad")
        with self.assertRaises(ValueError):
            play({PAIRS[1]: self.task}, unexpected, prefix="bad")
        self.task.case["target_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            play(self.tasks, unexpected, prefix="bad")

    def test_different_failure_points_never_trigger_retries(self):
        for phase in (LOOKUP, FINAL):
            def invalid(req):
                if req.content["operation"] == phase:
                    return Reply(req.model, "completed", None, (dict(status="ok", usage={}),))
                return fake_adapter("selective")(req)
            trial = play(self.tasks, invalid, prefix="invalid")
            self.assertEqual(len(trial["calls"]), 2 if phase == LOOKUP else 6)
            for row in trial["rows"]:
                self.assertEqual(row["status"], "invalid_response")
                self.assertFalse(row["submitted"] or row["delivered"])
                self.assertEqual(row["catalog"], 768 if phase == FINAL and row["required"] != "neither" else 0)
        for reply in (Reply(SOURCE, "completed", None),
                      Reply(SOURCE, "unknown", None, (dict(status="unknown", usage={}),))):
            with self.assertRaises(ValueError):
                play(self.tasks, lambda _: reply, prefix="unsafe")

    def test_original_and_reversed_world_enumeration_agree(self):
        for model in (SOURCE, TRANSFER_MODEL):
            def simulate(req):
                name, args = scripted(req.content, "selective")
                decoded = req.decode_response(req.kind, fixture(req, [(name, args)]))
                return Reply(req.model, "completed", decoded["response"], (dict(status="ok", usage={}),))
            def run(tasks):
                report = play(tasks, simulate, model=model, prefix="ordered")
                fingerprints = {row["slot"]: row["request_sha256"] for row in report["calls"]}
                rows = {}
                for row in report["rows"]:
                    refs = [fingerprints[s] for s in row["slots"]]
                    rows[row["required"]] = row | dict(slots=refs)
                return rows
            self.assertEqual(run(self.tasks), run(dict(reversed(self.tasks.items()))))
