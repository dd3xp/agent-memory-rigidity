import unittest
from copy import deepcopy
from pathlib import Path

from rigidity_benchmark.runner import load
from rigidity_benchmark.terminal_edits import analyze, classify, edits

RESULTS = Path(__file__).resolve().parents[1] / "research/benchmark-results"
STUDIES = {"v6": RESULTS / "release-v6-native-order", "v7": RESULTS / "release-v7-matched-route"}
BAD = {"action": ["materialize", "replay_then_select"], "status": "materialized",
       "state": {"candidate_sha256": "old"}}
CORRECT = "select_then_replay"


def partition_from_hashes(source):
    """Independent check using verified output hashes, without executing alternative paths."""
    graphs = load(source / "graphs.json")
    cases = {(c["layout"], c["world"], c["openness"], c.get("menu")): c for c in graphs["evaluation"]}
    labels = {}
    for e in load(source / "result.json")["episodes"]:
        case = cases[e["layout"], e["world"], e["openness"], e.get("menu")]
        key = e["first_slot"]
        if e["result"]["exact"]:
            labels[key] = "observed"
            continue
        labels[key] = "residual"
        last = e["states"][-1]
        events = e["result"]["trace"][last["trace_position"]:]
        if not events:
            continue
        tail = events[-1]
        if tail.get("reason") == "incorrect_release":
            if len(events) >= 2 and events[-2]["status"] == "materialized" and last["catalog_known"]:
                labels[key] = "order"
        elif tail["status"] in {"read", "materialized"} and tail["state"]["actions_left"]:
            if tail["state"]["candidate_sha256"] == case["target_sha256"]:
                labels[key] = "submission"
            elif tail["status"] == "materialized" and last["catalog_known"]:
                labels[key] = "joint"
    return labels


class TerminalEditsTests(unittest.TestCase):
    def test_budget_and_receipt_gate_are_independent(self):
        original = deepcopy(BAD)
        self.assertEqual(edits([BAD], CORRECT, False, 1)["both"], [BAD["action"], ["publish"]])
        self.assertEqual(edits([BAD], CORRECT, True, 0)["both"], [["materialize", CORRECT]])
        self.assertEqual(edits([BAD], CORRECT, True, 1)["both"], [["materialize", CORRECT], ["publish"]])
        self.assertEqual(BAD, original)

    def test_no_second_decision_or_skipping_a_rejection(self):
        failed = {"status": "rejected", "reason": "reset_required", "action": ["read", "source/base"]}
        branches = edits([BAD, failed], CORRECT, True, 10)
        self.assertTrue(all(batch == branches["observed"] for batch in branches.values()))
        self.assertFalse(any(edits([], CORRECT, True, 1).values()))

    def test_no_duplicate_submission_or_candidate_invention(self):
        denied = {"action": ["publish"], "status": "rejected", "reason": "incorrect_release"}
        branches = edits([BAD, denied], CORRECT, True, 1)
        self.assertEqual(branches["both"], [["materialize", CORRECT], ["publish"]])
        self.assertEqual(branches["publish_only"], branches["observed"])
        read = {"action": ["read", "source/base"], "status": "read", "state": {"candidate_sha256": None}}
        self.assertEqual(edits([read], CORRECT, True, 3)["both"], [read["action"]])

    def test_fail_closed_on_unexpected_interaction(self):
        with self.assertRaises(ValueError):
            classify({"observed": False, "order_only": True, "publish_only": True, "both": True})

    def test_physical_and_hash_only_reconstructions_agree(self):
        for version, source in STUDIES.items():
            with self.subTest(version=version):
                result = analyze(source)
                self.assertEqual(result, load(RESULTS / "terminal-edits" / (version + ".json")))
                independent = partition_from_hashes(source)
                self.assertEqual({row["first_slot"]: row["label"] for row in result["rows"]}, independent)
                self.assertEqual(len(independent), result["total"]["assigned"])
                self.assertEqual(result["model_calls"], 0)
