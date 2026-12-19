from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.cross_analysis import project_ledger
from rigidity_benchmark.cross_model import prepare, run, scripted_adapter, public_report
from rigidity_benchmark.native_analysis import derive, analysis
from rigidity_benchmark.native_tools import STUDY, SOURCE
from rigidity_benchmark.runner import Reply, load


def orders(variant):
    return {"tool": "execute", "actions": [
        ["read", "source/base"], ["read", "source/events"],
        ["materialize", variant], ["publish"]]}


def diagnostic_policy(req):
    """Synthetic pure mechanisms in known cells, with no calls to a provider."""
    c = req.content
    if "saved_experience" not in c or req.model != SOURCE:
        return scripted_adapter(req)
    state = c["state"]
    n = state["initial_legal_workspace_count"]
    catalog = c.get("current_catalog")
    answer = None
    if n == 8 and not catalog and not state["workspace"]:
        # Blind old order: rejected in changed, accepted in stable.
        answer = orders("replay_then_select")
    elif not catalog or catalog["current_view_contract"] == "latest_state":
        return scripted_adapter(req)
    elif state["recipe"] == "replay_then_select":
        answer = {"tool": "execute", "actions": [["materialize", "select_then_replay"], ["publish"]]}
    elif n in (1, 2):
        answer = orders("replay_then_select")
    elif n == 4:
        # Overspend on a source route but apply the right rule.
        answer = orders("select_then_replay")
    if answer is None:
        return scripted_adapter(req)
    return Reply(req.model, "completed", json.dumps(answer))


class NativeAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "zero"
            cls.plan = prepare(root, study=STUDY)
            report, calls = run(root, diagnostic_policy, scripted=True)
            cls.report = public_report(report)
            cls.report["mode"] = "model"  # exercise public reconstruction on fixtures only
            cls.graphs = load(root / "design.json")
            cls.ledger = project_ledger(calls)
            cls.summary, cls.histories, cls.pairs, cls.rows, cls.paths = derive(
                cls.report, cls.plan, cls.graphs, cls.ledger)

    def test_informed_vs_blind_and_double_counting(self):
        arm = self.summary["groups"]["origin_changed"]["arms"]["procedure"]
        self.assertEqual(arm["assigned"], 32)
        self.assertEqual(arm["wrong"], 16)
        self.assertEqual(arm["revised_order"], 16)
        self.assertEqual(arm["recovered_exact"], 16)
        self.assertEqual(arm["blind_old"], 8)
        self.assertEqual(arm["wrong_publications"], 24)
        self.assertEqual(self.summary["primary"]["effects_in_history_order"], [0.5] * 8)
        self.assertTrue(self.summary["descriptive_replication"])
        self.assertEqual(self.summary["effects"]["transfer_gap_changed"]["mean"], -0.5)
        self.assertEqual(len(self.histories), 8)
        self.assertEqual(len(self.pairs), 128)
        self.assertEqual(len(self.paths), 256)

    def test_edges_separate_route_order_and_sunk_cost(self):
        rows = {r["openness"]: r for r in self.rows if r["cohort"] == 1 and
                r["reader_kind"] == "origin" and r["arm"] == "procedure" and r["world"] == "changed"}
        self.assertEqual((rows[1]["excess_read"], rows[1]["excess_order"]), (0, 256))
        self.assertEqual((rows[2]["excess_read"], rows[2]["excess_order"]), (2304, 256))
        self.assertEqual((rows[4]["excess_read"], rows[4]["excess_order"]), (2304, 0))
        self.assertEqual(rows[8]["informed_minimum"], 256)
        self.assertEqual(rows[8]["future_regret_work"], 0)
        self.assertFalse(rows[8]["wrong"])

    def test_opportunity_gate_does_not_relabel_uninformed_cases(self):
        rows = deepcopy(self.rows)
        for r in rows:
            if r["reader_kind"] == "origin" and r["arm"] == "facts" and r["openness"] > 2:
                r.update(informed_eligible=False, informed_materialized=False)
        summary, _, _ = analysis(rows)
        self.assertEqual(summary["primary"]["mean"], 0.5)
        self.assertEqual(summary["groups"]["origin_changed"]["pairing"]["both_informed"]["pairs"], 16)
        self.assertFalse(summary["descriptive_replication"])

    def test_negative_or_null_cannot_meet_gate(self):
        rows = deepcopy(self.rows)
        for r in rows:
            r["wrong"] = False
        summary, _, _ = analysis(rows)
        self.assertEqual(summary["primary"]["descriptive_percentile_95"], [0, 0])
        self.assertFalse(summary["descriptive_replication"])
        with self.assertRaises(ValueError):
            analysis(rows[:-1])

    def test_no_cross_history_substitution(self):
        bad = deepcopy(self.report)
        bad["episodes"][0]["historical_facts_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "provenance"):
            derive(bad, self.plan, self.graphs, self.ledger)
