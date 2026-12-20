"""Self-contained tests. All decisions and provider replies are synthetic."""
from copy import deepcopy
from itertools import count
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.acquisition_design import BOUNDARY, CLOSED
from rigidity_benchmark.durable_native import DurableNative, NativeArchive
from rigidity_benchmark.incumbent_design import plan, allowed_slots
from rigidity_benchmark.incumbent_score import exact, summarize
from rigidity_benchmark.incumbent_trial import execute, prepare
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.semantic_design import RECIPE
from rigidity_benchmark.split_learning_control import fixture
from tests.test_selective import scripted, synthetic


def native_fixture():
    serial = count()

    def sender(url, raw, key, kind):
        c = json.loads(json.loads(raw)["contents"][0]["parts"][0]["text"])
        if "historical_episodes" in c:
            call = dict(name="save_workflow", args=dict(workflow="Compare the evidence."))
        else:
            w = c["available_workspaces"][0]
            orders = c["current_catalog"]["current_view_contract"]
            steps = ["read "+f for f in w["artifacts"]]
            steps += [" ".join([w["kind"], RECIPE[orders["east"]], RECIPE[orders["west"]]]), "publish"]
            if c.get("prepublication_check") == "verified":
                steps = ["publish"]
            call = dict(name="execute", args=dict(actions=steps))
        reply = dict(modelVersion=SOURCE, responseId=f"fixture-{next(serial)}",
                     candidates=[dict(finishReason="STOP", content=dict(parts=[dict(functionCall=call)]))])
        return 200, {}, canonical(reply), None
    return sender


class Incumbent(unittest.TestCase):
    def test_allocation(self):
        layout = plan()
        self.assertEqual(len(allowed_slots(layout)), 216)
        for g in layout["schedule"]:
            self.assertEqual(sorted(g["goals"]), ["east", "neither", "west"])
            seq = g["sequence"]
            for i in (0, 2, 4):
                self.assertEqual({seq[i]["arm"], seq[i+1]["arm"]}, {"facts", "note"})
                self.assertEqual(seq[i]["goal"], seq[i+1]["goal"])
        layout["schedule"][0]["sequence"].reverse()
        with self.assertRaises(ValueError):
            allowed_slots(layout)

    def test_exact(self):
        self.assertIsNone(exact([])["two_sided_p"])
        self.assertEqual(exact([0]*16)["two_sided_p"], 1)
        self.assertFalse(exact([1]*5)["supports_direct_loss"])
        self.assertFalse(exact([-1]*6)["supports_direct_loss"])
        self.assertTrue(exact([1]*6+[0]*3)["supports_direct_loss"])
        self.assertEqual(exact([1]*6+[-1]*2)["two_sided_p"], 74/256)

    def test_empty_roster(self):
        with TemporaryDirectory() as td:
            result, calls = execute(Path(td), plan(), fixture(("wrong", "wrong", "record")), workers=2)
        self.assertEqual(len(calls), 24)
        self.assertEqual(summarize(plan(), result)["registered"]["n"], 0)

    def test_single_and_reversed_loss(self):
        def probe(req):
            c = req.content
            if not req.memory:
                self.assertEqual(c["rules"]["catalog"], CLOSED)
                self.assertTrue(c["rules"]["final"].endswith(BOUNDARY))
                self.assertEqual(c["actual_tool_receipts"][-1]["status"], "catalog_inspected")
            if 3 < int(req.slot.split("-")[1]) <= 24:
                return fixture(("wrong", "wrong", "record"))(req)
            return scripted(req)
        with TemporaryDirectory() as td:
            root = Path(td)
            data, calls = execute(root, plan(), probe, workers=2)
            self.assertEqual(len(calls), 48)
            self.assertEqual(summarize(plan(), data)["registered"]["net"], 8)
            bad = deepcopy(data["histories"])
            bad[0]["facts"][0]["outcome"] = "not_submitted"
            with self.assertRaises(ValueError):
                prepare(root/"bad", plan(), bad)
            for i in range(0, 24, 2):
                a, b = data["rows"][i:i+2]
                for field in ("commands", "outcome"):
                    a[field], b[field] = b[field], a[field]
            self.assertEqual(summarize(plan(), data)["registered"]["net"], -8)
            data["rows"].pop()
            with self.assertRaises(ValueError):
                summarize(plan(), data)

    def test_two_failures_are_not_a_saved_delivery(self):
        def responder(req):
            if int(req.slot.split("-")[1]) <= 24:
                return scripted(req) if int(req.slot.split("-")[1]) <= 3 else fixture(("wrong","wrong","record"))(req)
            if "saved_experience" in req.content:
                return synthetic(req, ["publish"])
            return synthetic(req, ["reset", "publish"])
        with TemporaryDirectory() as td:
            data, _ = execute(Path(td), plan(), responder)
        stats = summarize(plan(), data)
        self.assertEqual(stats["registered"]["net"], 0)
        self.assertTrue(all(r["note"]["direct"] and not r["facts"]["direct"] for r in stats["changed"]))

    def test_durable_native_replay(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            layout = plan()
            live = DurableNative(root, allowed_slots(layout), {"google":"unused"}, {"google":"fixture"},
                                 sender=native_fixture())
            result, calls = execute(root/"suite", layout, live, workers=4)
            self.assertEqual(len(calls), 216)
            replay = NativeArchive(root)
            self.assertEqual((result, calls), execute(root/"suite", layout, replay))
            replay.complete()
            scores = summarize(layout, result)
            self.assertEqual(scores["registered"]["n"], 64)
            self.assertTrue(all(r["facts"]["efficient"] and r["note"]["efficient"]
                                for r in scores["changed"]+scores["stable"]))

    def test_unknown_pauses(self):
        touched = []
        def error(req):
            touched.append(req.slot)
            return Reply(req.model, "unknown", None, (dict(status="unknown", usage={}),), "fixture")
        with TemporaryDirectory() as td, self.assertRaises(ValueError):
            execute(Path(td), plan(), error)
        self.assertEqual(touched, ["formal-0001"])
