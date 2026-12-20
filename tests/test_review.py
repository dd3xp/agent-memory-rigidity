import unittest
from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.review_design import (
    CALL_CAP, NOTES, REVIEWS, make_plan, qualify, reconstruct, verdict,
)
from rigidity_benchmark.review_score import evaluate, paired, replay, summary
from rigidity_benchmark.review_trial import execute, key, make_requests
from rigidity_benchmark.runner import load
from rigidity_benchmark.semantic_design import RECIPE

if __package__:
    from .test_competitive import simulate
else:
    from test_competitive import simulate


PARENT = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v17-withdrawal"


def controlled(req):
    data = req.content
    actions = ["publish"]
    if data["prepublication_check"] == "mismatch" or "saved_experience" not in data:
        order = RECIPE[data["current_catalog"]["current_view_contract"]]
        actions.insert(0, "materialize "+order)
    return simulate(req, "execute", {"actions": actions})


class TestReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        cls.original = make_plan(cls.sites)
        notes = {}
        for _, job, data in cls.sites.values():
            k = job["block"], job["learned"]
            notes[k] = "Test note for %s %s" % k
            data["note_sha256"] = digest(canonical(notes[k]))
        cls.notes = notes
        cls.plan = make_plan(cls.sites)
        cls.spec = next(s for s in cls.plan["schedule"] if s["candidate"] == "wrong")
        cls.report, cls.calls = execute(Path(tmp.name)/"suite", cls.sites, cls.plan, notes, controlled, workers=4)
        cls.rows = replay(cls.sites, cls.plan, cls.report, cls.calls)

    def test_frozen_census(self):
        self.assertEqual(self.original, load(PARENT.parent/"release-v18-review/plan.json"))
        self.assertEqual(qualify(self.original)["wrong_previously_submitted"], 52)
        self.assertEqual(self.original["excluded_no_candidate"], ["b4-A-shared-1"])
        self.assertEqual(len(self.calls), CALL_CAP)
        self.assertFalse(any(c["physical_attempts"] for c in self.calls))

    def test_no_rejection_or_delivery_leaks(self):
        for spec in self.plan["schedule"]:
            site = self.sites[spec["folder"]]
            task, job, _ = site
            before = deepcopy(task.trail)
            truth = verdict(task)
            offers = make_requests(site, spec, self.notes[job["block"], job["learned"]])
            common = set()
            for arm, req in offers.items():
                body = deepcopy(req.content)
                self.assertEqual(body.pop("prepublication_check"), truth if arm.endswith("shown") else "withheld")
                self.assertEqual("saved_experience" in body, arm.startswith("keep"))
                body.pop("saved_experience", None)
                self.assertEqual(body["state"]["actions_left"], 16)
                self.assertFalse(body["state"]["published"])
                self.assertNotIn("candidate", body["state"])
                self.assertEqual([e["status"] for e in body["actual_tool_receipts"]],
                                 ["catalog_inspected", "read", "read", "materialized"])
                common.add(canonical(body))
            self.assertEqual(len(common), 1)
            self.assertEqual(task.trail, before)

    def test_randomized_pairs_are_contiguous(self):
        positions = Counter()
        for spec in self.plan["schedule"]:
            seq = spec["sequence"]
            for i in (0, 2):
                self.assertEqual(seq[i]["note"], seq[i+1]["note"])
                self.assertEqual({seq[i]["review"], seq[i+1]["review"]}, set(REVIEWS))
                positions[key(seq[i])] += 1
        self.assertEqual(set(positions), {n+"_"+r for n in NOTES for r in REVIEWS})

    def test_cross_history_rejected(self):
        with self.assertRaises(ValueError):
            make_requests(self.sites[self.spec["folder"]], self.spec, "Unassigned note")

    def test_scores_separate_corrections_from_preservation(self):
        stats = summary(self.rows)
        self.assertEqual(stats["primary"]["net"], 55)
        self.assertEqual(stats["primary"]["extreme"], 2)
        self.assertEqual(stats["wrong"]["keep_masked"]["uncorrected_submission"], 55)
        self.assertEqual(stats["wrong"]["keep_shown"]["work"], 55*256)
        self.assertEqual(stats["correct"]["keep_shown"]["corrected_and_delivered"], 0)
        self.assertEqual(stats["correct"]["keep_masked"]["direct"], 56)
        self.assertEqual(stats["correct"]["withdraw_masked"]["delivery"], 56)
        self.assertEqual(stats["interaction_net"], 55)

    def test_replay_detects_changed_first_action(self):
        spec = self.plan["schedule"][0]
        arm = key(spec["sequence"][0])
        branch = deepcopy(self.report["sites"][0]["results"][arm])
        branch["submitted"]["actions"].insert(0, ["reset"])
        with self.assertRaises(ValueError):
            evaluate(self.sites[spec["folder"]], spec, spec["sequence"][0], branch, self.calls[0])

    def test_ties_and_reversals(self):
        a = dict(keep_shown=dict(ok=1), keep_masked=dict(ok=0))
        b = dict(keep_shown=dict(ok=0), keep_masked=dict(ok=1))
        tie = dict(keep_shown=dict(ok=0), keep_masked=dict(ok=0))
        self.assertEqual(paired([tie]*55, "keep", "ok")["p_two_sided"], 1)
        self.assertEqual(paired([a, a, b, tie], "keep", "ok")["p_two_sided"], 1)
        self.assertEqual(paired([b]*6+[tie], "keep", "ok")["p_two_sided"], 2/64)
