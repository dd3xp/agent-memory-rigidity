"""Offline checks for the preregistered grid, with no external model calls."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive import allowed_slots, prepare, run
from rigidity_benchmark.competitive_design import (
    CALL_CAP, COHORTS, EVALUATIONS, instance, open_design, question,
)
from rigidity_benchmark.competitive_episode import completion, execute, snapshot
from rigidity_benchmark.competitive_tools import CompetitiveRequest
from rigidity_benchmark.native_requests import TRANSFER_MODEL
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.semantic_design import RECIPE
from rigidity_benchmark.strategy_lab import ALGORITHMS
if __package__:
    from .test_native_tools import fixture
else:
    from test_native_tools import fixture


def simulate(req, name, args):
    decoded = req.decode_response(req.kind, fixture(req, [(name, args)]))
    return Reply(req.model, decoded["status"], decoded["response"], response_id=decoded["id"],
                 reported_effort=decoded["reported_effort"])


def scripted_adapter(req):
    if req.memory:
        return simulate(req, "save_workflow", {"workflow": "Verify contract and use the cheapest workspace."})
    if "current_catalog" not in req.content:
        return simulate(req, "inspect_catalog", {})
    catalog = req.content["current_catalog"]
    family = min(catalog["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    actions = ["read " + a["artifact"] for a in family["artifacts"]]
    fields = {"actions": actions + [family["kind"] + " " + RECIPE[catalog["current_view_contract"]], "publish"]}
    if req.asked:
        q = req.content["record_question"]
        flags = q["visible_in_order"]
        present = bool(flags[-1]) if catalog["current_view_contract"] == "latest_state" else any(flags)
        expected = "yes" if present == (q["is_final_record"] == "present") else "no"
        fields["prediction"] = str(q["choices"].index(expected))
    return simulate(req, "execute", fields)


class CompetitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name) / "check"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)

    def test_slots_and_physical_balance(self):
        self.assertEqual((CALL_CAP, EVALUATIONS, COHORTS), (1784, 576, 8))
        self.assertEqual(len(allowed_slots(self.plan)), 1784)
        self.assertEqual(len(self.plan["release_digests"]), 32)
        for h in range(1, 9):
            rows = [c for c in self.design["evaluation"] if c["cohort"] == h]
            self.assertEqual(len({c["records_seed"] for c in rows}), 1)
            self.assertEqual(len({c["target_sha256"] for c in rows}), 2)
            self.assertEqual({c["anchor"] for c in rows}, {f"w{h-1}"})
            jobs = [j for j in self.plan["schedule"] if j["cohort"] == h]
            self.assertEqual(sum(j["probe"] == "natural" for j in jobs), 56)
            self.assertEqual(sum(j["reader_model"] == TRANSFER_MODEL for j in jobs), 28)
            for panel in ("fixed", "swap"):
                for world in ("stable", "changed"):
                    variants = [c for c in rows if c["panel"] == panel and c["world"] == world]
                    self.assertEqual(len(variants), 4 if panel == "fixed" else 3)

    def test_every_physical_path(self):
        from itertools import permutations
        for c in self.design["learning"] + self.design["evaluation"]:
            task = instance(self.root, c)
            task.apply([["inspect_catalog"]])
            kinds = set()
            cheapest = set()
            for w in task.catalog["verified_workspaces"]:
                op = w["kind"]
                kinds.add(op)
                for files in permutations(w["artifacts"]):
                    for order in RECIPE.values():
                        trial = instance(self.root, c)
                        self.assertEqual(completion(trial, 1)["additional_work"], 6144)
                        trial.apply([["read", files[0]["artifact"]]])
                        price = 256 + sum(a["bytes"] for a in files)
                        self.assertEqual(completion(trial, 1)["additional_work"], price - trial.artifact_bytes)
                        trial.apply([["read", files[1]["artifact"]], [op, order], ["publish"]])
                        self.assertEqual(trial.published, order == RECIPE[c["contract"]])
                        self.assertEqual(trial.operation_work + trial.artifact_bytes, price)
                        if price == 6144:
                            cheapest.add(op)
                        else:
                            self.assertEqual(price, 9216)
            self.assertEqual(kinds, set(ALGORITHMS))
            self.assertEqual(len(cheapest), c["level"])

    def test_schema_status_and_masking(self):
        for model in (SOURCE, TRANSFER_MODEL):
            task = instance(self.root, self.design["evaluation"][0])
            item = question(1, "diagnostic")
            data = snapshot(task, [], None, None, 0, item)
            self.assertNotIn("current_catalog", data)
            self.assertNotIn("record_question", data)
            req = CompetitiveRequest("formal-0001", model, data)
            self.assertIsNone(simulate(req, "execute", {"actions": ["publish"], "prediction": "0"}).text)
            task.apply([["inspect_catalog"]])
            asked = snapshot(task, [], None, None, 1, item)
            req = CompetitiveRequest("formal-0002", model, asked)
            self.assertNotIn("answer", asked["record_question"])
            self.assertIn(b'"prediction"', req.wire_bytes())
            for op in ALGORITHMS:
                for answer in ({}, {"prediction": "0"}, {"prediction": 7}):
                    args = {"actions": [op + " select_then_replay"]} | answer
                    reply = json.loads(simulate(req, "execute", args).text)
                    self.assertEqual(reply["actions"][0], [op, "select_then_replay"])
            self.assertIsNone(simulate(req, "execute", {"actions": ["inspect_catalog"]}).text)
            raw = fixture(req, [("inspect_catalog", {}), ("execute", {"actions": ["reset"]})])
            self.assertIsNone(req.decode_response(req.kind, raw)["response"])

    def test_no_answer_feedback_or_extra_turn(self):
        case = next(c for c in self.design["evaluation"] if c["world"] == "changed")
        item = question(1, "diagnostic")
        answer = str(item.key(case["contract"]))
        def wrong(req):
            if not req.asked:
                return simulate(req, "inspect_catalog", {})
            self.assertNotIn("prediction", req.content.get("tool_feedback", {}))
            if not req.content["state"]["staged"]:
                return simulate(req, "execute", {"actions": ["read w0/0", "read w0/1"],
                                                 "prediction": str(1-int(answer))})
            return simulate(req, "execute", {"actions": ["materialize replay_then_select", "publish"],
                                             "prediction": answer})
        entry, calls = execute(instance(self.root, case), [], None, SOURCE, 1, wrong, item=item)
        self.assertEqual(len(calls), 3)
        self.assertFalse(entry["result"]["exact"])
        self.assertEqual([s.get("attached") for s in entry["states"]], [None, False, True])
        self.assertEqual(entry["states"][-1]["prediction"], "right")
        self.assertEqual(entry["states"][-1]["repair"], "no_budget")

    def test_grid_blinding_delivery_and_grading(self):
        report, audit = run(self.root, scripted_adapter, scripted=True)
        self.assertEqual(len(audit), 1192)
        self.assertEqual(report["exposure_checks"]["wire_groups"], 32)
        self.assertEqual(report["physical_model_requests"], 0)
        for e in report["episodes"]:
            self.assertTrue(e["result"]["exact"])
            self.assertEqual(e["result"]["charged_work"], 6912)
            self.assertEqual(e["memory_exposed"], e["arm"] == "procedure")
            last = e["states"][-1]
            self.assertEqual(last.get("prediction"), None if e["probe"] == "natural" else "right")
