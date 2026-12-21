"""Synthetic controls and native parser tests. Never contact a provider."""
from copy import deepcopy
from functools import partial
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.split_tools import FINAL
from rigidity_benchmark.third42_request import ReleaseRequest
from rigidity_benchmark.third42_trial import bounded_sender, execute
from rigidity_benchmark.third42_check import scripted
from rigidity_benchmark.third42_design import plan, SOURCE
from rigidity_benchmark.third42_score import summarize
from rigidity_benchmark.third_view import ALL, VIEWS


def synthetic(policy, drop=(), workers=2):
    roster = plan()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        report, audit = execute(root, roster, partial(scripted, policy=policy, drop=drop), workers=workers)
        locked = json.loads((root/"locked.json").read_bytes())
        expected = {c["slot"]: c["request_sha256"] for c in audit if c["phase"] == "evaluation"}
        if locked["inputs"] != expected or len(list(root.glob("*.json"))) != 9+len(expected):
            raise AssertionError("Unexpected input checkpoint")
    return report, audit, summarize(roster, report)


class Controls(unittest.TestCase):
    def test_reverse(self):
        _, audit, stats = synthetic("mixed")
        self.assertEqual(len(audit), 184)
        self.assertEqual(stats["registered"]["net"], -32)
        self.assertEqual(stats["registered"]["risk"], 32)

    def test_both_copy(self):
        report, _, stats = synthetic("both")
        self.assertEqual(stats["registered"]["two_sided_p"], 1)
        for row in stats["cells"]:
            if row["changed"]:
                self.assertEqual(row["labels"], {"off": "correct", "uniform": "assigned", "mixed": "assigned"})
        tampered = deepcopy(report)
        tampered["rows"][0]["outcome"]["work"] = 0
        with self.assertRaises(ValueError):
            summarize(plan(), tampered)
        report["rows"].reverse()
        with self.assertRaises(ValueError):
            summarize(plan(), report)

    def test_omissions(self):
        report, _, stats = synthetic("absent", workers=1)
        self.assertEqual(stats["registered"]["net"], 0)
        self.assertEqual(sum(not r["outcome"]["submitted"] for r in report["rows"]), 64)
        self.assertEqual(sum(r["outcome"]["work"] for r in report["rows"]), 96*12288)

    def test_one_group(self):
        report, audit, stats = synthetic("uniform", (1,))
        self.assertEqual(stats["eligible"], [2])
        self.assertEqual(len(audit), 104)
        self.assertEqual(len(report["histories"]), 8)
        self.assertEqual(stats["registered"]["net"], 16)
        self.assertEqual(stats["registered"]["two_sided_p"], 2/65536)

    def test_no_admission(self):
        report, audit, stats = synthetic("uniform", (1, 5))
        self.assertEqual(report["rows"], [])
        self.assertEqual(len(audit), 24)
        self.assertIsNone(stats["registered"])

    def test_budget(self):
        send = bounded_sender(lambda u, b, k, s: b)
        params = dict(maxOutputTokens=8192, thinkingConfig=dict(thinkingLevel="HIGH"))
        body = canonical(dict(generationConfig=params))
        with self.assertRaises(ValueError):
            send("", body, "", "responses")
        with self.assertRaises(ValueError):
            send("", b" "*32769, "", "google")
        with self.assertRaises(ValueError):
            send("", body.replace(b"HIGH", b"LOW"), "", "google")
        for _ in range(200):
            self.assertEqual(send("", body, "", "google"), body)
        with self.assertRaises(RuntimeError):
            send("", body, "", "google")


class Native(unittest.TestCase):
    def setUp(self):
        self.req = ReleaseRequest("formal-0001", SOURCE, dict(operation=FINAL, available_workspaces=[
            dict(workspace="w0", kind="materialize")]))
        self.args = dict(first=0, workspace="w0", east=ALL, west="select_then_replay")

    def response(self, *parts):
        data = dict(modelVersion=SOURCE, responseId="fixture", candidates=[
            dict(finishReason="STOP", content=dict(parts=list(parts)))])
        return canonical(data)

    def call(self, **changes):
        return dict(functionCall=dict(name="release", args={**self.args, **changes}))

    def test_replay_all(self):
        data = self.req.decode_response("google", self.response(self.call()))
        self.assertEqual(json.loads(data["response"]), self.args)
        self.assertTrue(data["native_tool"]["accepted"])
        spec = json.loads(self.req.wire_bytes())["tools"][0]["functionDeclarations"][0]["parameters"]
        self.assertEqual(set(spec["required"]), set(self.args))
        for side in ("east", "west"):
            self.assertEqual(set(spec["properties"][side]["enum"]), set(VIEWS))

    def test_no_guessing(self):
        incomplete = self.call()
        del incomplete["functionCall"]["args"]["west"]
        for call in (self.call(first=True), self.call(workspace="w7"), self.call(east="unknown"),
                     self.call(extra="x"), incomplete, self.call(first=1.0)):
            self.assertIsNone(self.req.decode_response("google", self.response(call))["response"])

    def test_multiple_or_duplicate(self):
        good = self.response(self.call())
        dup = good.replace(b'"first":0', b'"first":1,"first":0')
        self.assertNotEqual(good, dup)
        for raw in (dup, self.response(self.call(), self.call()), self.response(dict(text="ok"), self.call())):
            self.assertIsNone(self.req.decode_response("google", raw)["response"])
