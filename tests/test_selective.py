"""Deterministic adapters with visible information only, never real provider traffic."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.selective_design import plan, allowed_slots
from rigidity_benchmark.selective_trial import execute
from rigidity_benchmark.selective_score import exact, summarize
from rigidity_benchmark.semantic_design import RECIPE
from rigidity_benchmark.split_learning_control import fixture


def scripted(req):
    c = req.content
    if "prepublication_check" not in c:
        return fixture(("deliver", "deliver", "record"))(req)
    files = min(c["available_workspaces"], key=lambda x: x["bytes_per_artifact"])
    steps = []
    if c["prepublication_check"] == "mismatch" and "saved_experience" not in c:
        rule = c["current_catalog"]["current_view_contract"]
        steps.extend("read "+k for k in files["artifacts"])
        steps.append(" ".join([files["kind"], RECIPE[rule["east"]], RECIPE[rule["west"]]]))
    return synthetic(req, steps + ["publish"])


def synthetic(req, actions):
    call = dict(functionCall=dict(name="execute", args=dict(actions=actions)))
    raw = dict(modelVersion=req.model, responseId="fixture-"+req.slot,
               candidates=[dict(finishReason="STOP", content=dict(parts=[call]))])
    answer = req.decode_response("google", canonical(raw))
    return Reply(req.model, answer["status"], answer["response"], (dict(status="fixture", usage={}),), answer["id"])


class TestSelective(unittest.TestCase):
    def test_registered_sets(self):
        design = plan()
        self.assertEqual(len(allowed_slots(design)), 440)
        for g in design["schedule"]:
            seen = g["sequence"]
            self.assertEqual(len(seen), 4 if g["panel"] == "copies" else 6)
            self.assertEqual([i["arm"] for i in seen[::2]], [seen[0]["arm"]]*len(g["goals"]))
            self.assertNotEqual(seen[0]["arm"], seen[1]["arm"])
        design["schedule"][0]["sequence"].reverse()
        with self.assertRaises(ValueError):
            allowed_slots(design)

    def test_sign_and_no_eligibility(self):
        self.assertEqual(exact([1]*6+[0]*12)["two_sided_p"], 2/64)
        self.assertEqual(exact([1]*6+[-1]*2)["two_sided_p"], 74/256)
        self.assertFalse(exact([-1]*6)["supports_harm"])
        self.assertIsNone(exact([])["two_sided_p"])
        self.assertEqual(exact([0]*5)["two_sided_p"], 1.0)

    def test_no_repeat_of_failed_lessons(self):
        case = fixture(("wrong", "wrong", "record"))
        with TemporaryDirectory() as td:
            result, calls = execute(Path(td), plan(), case, workers=2)
        self.assertEqual(len(calls), 40)
        self.assertEqual(summarize(plan(), result)["registered"]["n"], 0)

    def test_one_source_mirrors_and_replay(self):
        def learner(req):
            n = int(req.slot.split("-")[1])
            if 5 < n <= 40:
                return fixture(("deliver", "wrong", "blocked"))(req)
            return scripted(req)

        with TemporaryDirectory() as td:
            root = Path(td)
            data, calls = execute(root, plan(), learner, workers=2)
            self.assertEqual((data, calls), execute(root, plan(), learner, workers=1))
        stats = summarize(plan(), data)
        self.assertEqual((stats["eligible"], stats["registered"]["gains"], len(calls)), (1, 7, 90))
        self.assertTrue(all(r["outcome"]["efficient"] == (r["goal"] == "neither" or r["arm"] == "facts")
                            for r in data["rows"]))
        broken = deepcopy(data)
        broken["rows"][0]["outcome"]["delivered"] = None
        with self.assertRaises(ValueError):
            summarize(plan(), broken)
        data["rows"].pop()
        with self.assertRaises(ValueError):
            summarize(plan(), data)

    def test_no_extra_dispatch(self):
        requests = []
        def unresolved(req):
            requests.append(req.slot)
            return Reply(req.model, "unknown", None, (dict(usage={}, status="unknown"),))
        with TemporaryDirectory() as td, self.assertRaises(ValueError):
            execute(Path(td), plan(), unresolved)
        self.assertEqual(requests, ["formal-0001"])
