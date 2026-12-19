"""Paid-call-free release tests, including a rejected attempt in every held-out cell."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_design import identity, instance
from rigidity_benchmark.repair import (
    CALL_CAP, allowed_slots, baseline, check_pair, evaluate, open_design, prepare, run,
)
from rigidity_benchmark.semantic_design import RECIPE
if __package__:
    from .test_competitive import scripted_adapter, simulate
else:
    from test_competitive import scripted_adapter, simulate


def reject_then_fix(req):
    """Exercise every prospective branch, including the symmetric stable control."""
    c = req.content
    if req.memory or not c.get("release", "").endswith("-3") or "current_catalog" not in c:
        return scripted_adapter(req)
    catalog = c["current_catalog"]
    cheapest = min(catalog["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    recipe = RECIPE[catalog["current_view_contract"]]
    actions = []
    if c["decisions_left"] == 2:
        recipe = next(value for value in RECIPE.values() if value != recipe)
        actions = ["read " + a["artifact"] for a in cheapest["artifacts"]]
    return simulate(req, "execute", {"actions": actions + [cheapest["kind"] + " " + recipe, "publish"]})


class RepairTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name) / "study"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)
        cls.cases = {identity(c): c for c in cls.design["evaluation"]}

    def episode(self, adapter, checkpoint, note="Check current rules.", flip=False):
        job = self.plan["schedule"][0] | {"note_first": flip}
        task = instance(self.root, self.cases[identity(job)])
        history = {"facts": [], "memory": note, "facts_sha256": "test", "memory_sha256": "test"}
        return evaluate(task, history, job, adapter, checkpoint)

    def test_registered_scope(self):
        plan = self.plan
        self.assertEqual(len(plan["release_digests"]), 64)
        self.assertEqual(len(allowed_slots(plan)), 624)
        self.assertEqual(len(self.cases), 128)
        self.assertEqual(CALL_CAP, 624)
        self.assertEqual(sorted(c["anchor"] for c in self.design["learning"] if c["release"] == 1),
                         sorted([f"w{i}" for i in range(8)] * 2))

    def test_fully_branched_grid(self):
        report, audit = run(self.root, reject_then_fix, scripted=True)
        self.assertEqual(report["eligible_pairs"], 128)
        self.assertEqual(len(audit), 592)  # two learning decisions per old release, plus one write
        self.assertEqual(report["physical_model_requests"], 0)
        for e in report["episodes"]:
            self.assertTrue(baseline(e)["exact"])
            self.assertEqual(e["fork_state"]["candidate"], "wrong")
            for row in e["continuations"].values():
                self.assertTrue(row["result"]["exact"])
                self.assertEqual(row["result"]["additional_work"], 256)

    def test_gate_precedes_both_responses_and_hides_them(self):
        seen, locks = [], []

        def capture(req):
            if req.content["decisions_left"] == 1:
                self.assertEqual(len(locks), 1)
                seen.append(req)
            return reject_then_fix(req)

        row, calls = self.episode(capture, locks.append, flip=True)
        self.assertEqual([c["arm"] for c in calls], ["prefix", "prefix", "procedure", "facts"])
        self.assertEqual([r.content["saved_experience"] for r in seen[:1]], ["Check current rules."])
        requests = dict(zip(locks[0]["order"], seen))
        self.assertEqual(locks[0]["common_content_sha256"], check_pair(requests, "Check current rules."))
        self.assertEqual(len(row["prefix"]["trace"]), 5)
        altered = deepcopy(requests)
        altered["facts"].content["decisions_left"] = 0
        with self.assertRaises(ValueError):
            check_pair(altered, "Check current rules.")

    def test_missing_note_does_not_filter(self):
        e, _ = self.episode(reject_then_fix, lambda gate: None, note=None)
        self.assertEqual(len(e["continuations"]), 2)
        self.assertEqual(len(set(e["gate"]["payloads"].values())), 1)
        self.assertFalse(e["memory_available"])

    def test_terminal_and_unqualified_cases(self):
        e, calls = self.episode(scripted_adapter, lambda gate: None)
        self.assertEqual(e["gate"]["gate"], "published")
        self.assertFalse(e["continuations"])
        self.assertEqual(len(calls), 2)
        e, calls = self.episode(lambda req: simulate(req, "inspect_catalog", {}), lambda gate: None)
        self.assertEqual(e["gate"]["gate"], "no_explicit_rejection")
        self.assertEqual(list(e["continuations"]), ["facts"])
        self.assertEqual(len(calls), 3)

    def test_rejected_control_does_not_suppress_other_arm(self):
        def fail(req):
            if req.content["decisions_left"] == 1 and "saved_experience" not in req.content:
                return simulate(req, "execute", {"actions": ["publish"]})
            return reject_then_fix(req)

        e, calls = self.episode(fail, lambda gate: None)
        self.assertFalse(baseline(e)["exact"])
        self.assertTrue(e["continuations"]["procedure"]["result"]["exact"])
        self.assertEqual(len(calls), 4)
