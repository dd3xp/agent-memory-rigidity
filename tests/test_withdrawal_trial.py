"""No-model tests for the policy grid. Simulated tools use real environment transitions."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.runner import Reply, load
from rigidity_benchmark.withdrawal_design import (
    BLOCKS, CALL_CAP, EVALUATIONS, SOURCE_CAP, open_design, prepare, schedule, slot,
)
from rigidity_benchmark.withdrawal_policy import POLICIES, primary, rejected, summarize
from rigidity_benchmark.withdrawal_trial import allowed_slots, run
if __package__:
    from .test_competitive import simulate, scripted_adapter
    from .test_persistence_trial import maximum_adapter
else:
    from test_competitive import simulate, scripted_adapter
    from test_persistence_trial import maximum_adapter


def fallback(req):
    i = int(req.slot.split("-")[1])
    if i == 7 or i == SOURCE_CAP + 3:
        return Reply(req.model, "invalid_tool", None)
    if i == SOURCE_CAP + 2:
        return simulate(req, "execute", {"actions": ["reset"]})
    if i > SOURCE_CAP + BLOCKS and req.content["decisions_left"] == 2:
        if "current_catalog" not in req.content:
            return simulate(req, "inspect_catalog", {})
        return Reply(req.model, "invalid_tool", None)
    if i > SOURCE_CAP + BLOCKS and "saved_experience" in req.content:
        raise AssertionError("Late inspection caused unregistered exposure")
    return scripted_adapter(req)


class WithdrawalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store = TemporaryDirectory()
        cls.addClassCleanup(store.cleanup)
        cls.root = Path(store.name)/"trial"
        prepare(cls.root)
        cls.report, cls.audit = run(cls.root, maximum_adapter, workers=3, scripted=True)
        cls.episodes = cls.report["episodes"]
        cls.rows, cls.stats = summarize(cls.episodes)

    def test_ownership_and_counterbalance(self):
        design, plan = open_design(self.root)
        self.assertEqual(Counter(c["learned"] for c in design["learning"]), {"A": 8, "B": 8})
        self.assertEqual(len({c["anchor"] for c in design["learning"]}), 8)
        self.assertEqual(len({c["records_seed"] for c in design["learning"]+design["evaluation"]}), 24)
        self.assertEqual(len(allowed_slots(plan)), 624)
        counts = Counter((j["block"], j["learned"] == j["current"]) for j in schedule())
        self.assertEqual(len(counts), 2*BLOCKS)
        self.assertEqual(set(counts.values()), {7})
        for j in schedule():
            self.assertEqual(abs(int(slot(j, 3, "keep")[-4:]) - int(slot(j, 3, "withdraw")[-4:])), 1)
        plan["schedule"][0]["final_order"].reverse()
        with self.assertRaises(ValueError):
            allowed_slots(plan)

    def test_all_decisions_and_checkpointed_pairs(self):
        self.assertEqual([c["slot"] for c in self.audit], [f"formal-{i:04d}" for i in range(1, CALL_CAP+1)])
        self.assertEqual(self.report["physical_model_requests"], 0)
        self.assertEqual(self.report["eligible_pairs"], 112)
        self.assertEqual(sum(c.get("turn") == 1 for c in self.audit), 8)
        gates = load(self.root/"recovery-gates.json")
        for e, g in zip(self.episodes, gates, strict=True):
            self.assertEqual(e["recovery"], g)
            self.assertEqual(e["final_order"], g["order"])
            self.assertTrue(g["shared_sha256"])
            self.assertNotEqual(g["payloads"]["keep"], g["payloads"]["withdraw"])
            self.assertEqual(set(e["branches"]["note"]["finals"]), {"keep", "withdraw"})

    def test_rejection_and_non_submission_both_receive_followup(self):
        self.assertEqual(self.stats["changed"]["pairs"], 56)
        self.assertEqual(self.stats["stable"]["pairs"], 56)
        self.assertEqual(self.stats["stable"]["triggers"], 0)
        self.assertEqual(self.stats["primary"]["wins"], 56)
        self.assertEqual(self.stats["primary"]["p_two_sided"], 2/2**56)
        for r in self.rows:
            self.assertEqual(r["gate"], r["once" if r["changed"] else "always"])
            if r["changed"]:
                self.assertEqual(r["correction"], {"keep": "repeat", "withdraw": "switch"})
            self.assertEqual(r["gate"]["delivered"], 1)
            self.assertEqual(r["always"]["delivered"], int(not r["changed"]))

    def test_no_inspection_no_note_and_invalid_calls_keep_every_assignment(self):
        with TemporaryDirectory() as store:
            root = Path(store)/"trial"
            prepare(root)
            report, calls = run(root, fallback, scripted=True)
        rows, stats = summarize(report["episodes"])
        self.assertEqual(len(rows), EVALUATIONS)
        self.assertEqual(sum(c.get("turn") == 1 for c in calls), 8)
        self.assertEqual(report["eligible_pairs"], 0)
        self.assertEqual(stats["primary"]["p_two_sided"], 1)
        for key in ("stable", "changed"):
            self.assertEqual(stats[key]["opportunities"],
                             {"offered": 35, "model_invalid_tool": 7, "no_inspection": 7, "no_note": 7})
            self.assertEqual(stats[key]["n"], 56)
            for p in POLICIES:
                self.assertEqual(stats[key]["totals"][p]["delivered"], 7)
        self.assertTrue(all(r["gate"] == r["bare"] for r in rows))

    def test_no_final_decision_after_immediate_delivery(self):
        with TemporaryDirectory() as store:
            root = Path(store)/"trial"
            prepare(root)
            report, calls = run(root, scripted_adapter, scripted=True)
        _, stats = summarize(report["episodes"])
        self.assertEqual(sum(c.get("turn") == 3 for c in calls), 0)
        self.assertEqual(stats["primary"]["ties"], 56)
        self.assertFalse(stats["primary"]["supports_improvement"])
        self.assertEqual(stats["stable"]["totals"]["once"]["delivered"], 56)

    def test_missing_tampered_or_unresolved_cases_are_not_scored(self):
        for edit in ("skip", "duplicate", "drop_last", "transport", "cost"):
            with self.subTest(edit=edit):
                data = list(self.episodes)
                data[0] = deepcopy(data[0])
                last = data[0]["branches"]["note"]["finals"]
                if edit == "skip":
                    data.pop()
                elif edit == "duplicate":
                    data[0] = data[1]
                elif edit == "drop_last":
                    del last["keep"]
                elif edit == "transport":
                    last["keep"]["stop"] = last["keep"]["result"]["status"] = "model_transport"
                else:
                    last["withdraw"]["result"]["charged_work"] += 1
                with self.assertRaises(ValueError):
                    summarize(data)

    def test_observable_trigger_and_exact_reference(self):
        reject = dict(action=["publish"], status="rejected", reason="incorrect_release")
        self.assertTrue(rejected([reject]))
        self.assertFalse(rejected([reject | {"reason": "other"}]))
        self.assertFalse(rejected([reject | {"action": ["read"]}]))
        self.assertFalse(rejected([reject, dict(action=["reset"])]))
        def row(gate, always):
            return dict(trigger=True, gate=dict(delivered=gate, work=1), always=dict(delivered=always, work=2))
        p = primary([row(1, 0)]*5 + [row(0, 1)] + [row(0, 0)]*50)
        self.assertEqual((p["n"], p["net"], p["extreme"], p["permutations"]), (56, 4, 14, 64))
        self.assertFalse(p["supports_improvement"])
        self.assertFalse(primary([row(0, 1)]*56)["supports_improvement"])
