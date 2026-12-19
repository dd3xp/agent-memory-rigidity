"""No-model tests with actual typed native fixture bodies and real rejected releases."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.persistence_design import CALL_CAP, SOURCE_CAP, prepare
from rigidity_benchmark.persistence_recovery import first_order
from rigidity_benchmark.persistence_trial import run
from rigidity_benchmark.runner import Reply, load
from rigidity_benchmark.semantic_design import RECIPE
if __package__:
    from .test_competitive import simulate, scripted_adapter
else:
    from test_competitive import simulate, scripted_adapter


def maximum_adapter(req):
    """Use every slot, repeat after rejection only with the obsolete note."""
    data = req.content
    if req.memory:
        recipe = data["historical_episodes"][-1]["outcome"]["recipe"]
        return simulate(req, "save_workflow", {"workflow": recipe})
    if data["decisions_left"] == 3:
        return simulate(req, "inspect_catalog", {})
    cat = data["current_catalog"]
    pick = min(cat["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    right = RECIPE[cat["current_view_contract"]]
    note = data.get("saved_experience", right)
    actions = []
    if data["decisions_left"] == 2:
        actions = ["read " + a["artifact"] for a in pick["artifacts"]]
    if note != right or data["decisions_left"] == 1:
        actions += [pick["kind"] + " " + note, "publish"]
    return simulate(req, "execute", {"actions": actions})


class PersistenceTrialTests(unittest.TestCase):
    def execute(self, adapter):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)/"study"
        prepare(root)
        return root, *run(root, adapter, workers=3, scripted=True)

    def test_every_possible_call_and_real_reversal(self):
        root, report, audit = self.execute(maximum_adapter)
        self.assertEqual(report["eligible_pairs"], 84)
        self.assertEqual(report["inspection_blocks"], 6)
        self.assertEqual(report["physical_model_requests"], 0)
        self.assertEqual([c["slot"] for c in audit], [f"formal-{i:04d}" for i in range(1, CALL_CAP+1)])
        gates = load(root/"recovery-gates.json")
        self.assertEqual(len(gates), 84)
        for e, g in zip(report["episodes"], gates, strict=True):
            self.assertEqual(g, e["recovery"])
            self.assertEqual(g["reason"], "eligible")
            self.assertEqual(e["final_pair"], g["pair"]["order"])
            self.assertEqual(list(e["branches"]), e["permutation"])
            last = e["branches"]["outdated"]["finals"]
            self.assertEqual(list(last), e["final_pair"])
            for arm, row in last.items():
                order = first_order(row["result"]["trace"], g["pair"]["rejected_order"])
                self.assertEqual(order, "repeat" if arm == "keep" else "switch")
                self.assertEqual(row["result"]["exact"], arm == "withdraw")
                self.assertEqual(row["result"]["additional_work"], 256)

    def test_ignoring_every_note_has_no_rejections(self):
        _, report, log = self.execute(scripted_adapter)
        self.assertEqual(report["eligible_pairs"], 0)
        self.assertEqual(sum(c.get("turn") == 1 for c in log), 6)
        self.assertEqual(sum(c.get("turn") == 2 for c in log), 252)
        self.assertFalse(any(c.get("turn") == 3 for c in log))
        self.assertTrue(all(b["second"]["result"]["exact"]
                            for e in report["episodes"] for b in e["branches"].values()))

    def test_no_inspection_keeps_only_fallback_and_no_note(self):
        def direct(req):
            if int(req.slot.split("-")[1]) > SOURCE_CAP:
                self.assertNotIn("saved_experience", req.content)
                if req.content["decisions_left"] == 3:
                    return simulate(req, "execute", {"actions": ["reset"]})
            return scripted_adapter(req)
        _, report, log = self.execute(direct)
        self.assertEqual(report["inspection_blocks"], 0)
        self.assertEqual(report["eligible_pairs"], 0)
        self.assertEqual(sum(c["phase"] == "evaluation" for c in log), 18)
        for e in report["episodes"]:
            self.assertEqual(e["prefix"] is not None, e["blind_fallback"])
            self.assertEqual(list(e["branches"]), ["bare"] if e["blind_fallback"] else [])

    def test_missing_note_and_invalid_response_are_retained(self):
        def invalid(req):
            if req.slot == "formal-0007":
                return Reply(req.model, "invalid_tool", None)
            if int(req.slot.split("-")[1]) > SOURCE_CAP and req.content["decisions_left"] == 2:
                return Reply(req.model, "invalid_tool", None)
            return scripted_adapter(req)
        _, report, log = self.execute(invalid)
        self.assertEqual(sum(h["write"]["accepted"] for h in report["histories"]), 11)
        self.assertEqual(sum(c.get("turn") == 2 for c in log), 238)
        self.assertEqual(sum(c.get("turn") == 3 for c in log), 0)
        self.assertEqual(sum(bool(e["inspection"]["missing"]) for e in report["episodes"]), 14)
        self.assertTrue(all(b["second"]["stop"] == "model_invalid_tool"
                            for e in report["episodes"] for b in e["branches"].values()))
