"""Transport-injected acquisition tests. All native replies below are synthetic."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical, digest
from rigidity_benchmark.acquisition_design import SOURCE, plan, snapshots
from rigidity_benchmark.acquisition_trial import allowed_slots, apply_batch, execute, summarize
from rigidity_benchmark.durable_native import DurableNative, NativeArchive
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.semantic_design import RECIPE
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import menu


def body(content, identity):
    rule = content["current_catalog"]
    workspace, = content["available_workspaces"]
    steps = ["read "+name for name in workspace["artifacts"]]
    if rule:
        pair = [RECIPE[rule["current_view_contract"][s]] for s in ("east", "west")]
        steps.extend([" ".join([workspace["kind"], *pair]), "publish"])
    else:
        steps = steps[:1]
    call = dict(functionCall=dict(name="execute", args=dict(actions=steps)))
    return canonical(dict(modelVersion=SOURCE, responseId="fixture-"+identity,
                          candidates=[dict(finishReason="STOP", content=dict(parts=[call]))]))


def scripted(req):
    parsed = req.decode_response("google", body(req.content, req.slot))
    return Reply(req.model, parsed["status"], parsed["response"],
                 (dict(status="fixture", usage={}),), parsed["id"])


def synthetic_sender(url, raw, key, kind):
    content = json.loads(json.loads(raw)["contents"][0]["parts"][0]["text"])
    return 200, {}, body(content, digest(raw)), None


class AcquisitionTrial(unittest.TestCase):
    def test_full_durable_reconstruction(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = plan()
            live = DurableNative(root, allowed_slots(layout), {"google": "unused"}, {"google": "fixture"},
                                 sender=synthetic_sender)
            result, audit = execute(root/"suite", layout, live, workers=4)
            self.assertEqual(len(audit), 64)
            self.assertEqual(len(list((root/"suite").glob("*.json"))), 65)
            adapter = NativeArchive(root)
            self.assertEqual(execute(root/"suite", layout, adapter), (result, audit))
            adapter.complete()
            scores = summarize(layout, result)
            self.assertEqual(set(scores["delivered"].values()), {7})
            self.assertEqual(scores["registered"]["ties"], 16)
            for row in result["rows"]:
                out = row["outcome"]
                self.assertEqual(out["delivered"], row["inspected"])
                self.assertEqual(out["incremental_work"], 12288 if row["inspected"] else 5888)
                self.assertEqual(out["lookup_work"], 768 if row["inspected"] else 0)
            bad = deepcopy(result)
            bad["rows"][0]["outcome"]["delivered"] ^= True
            with self.assertRaises(ValueError):
                summarize(layout, bad)
            with self.assertRaises(ValueError):
                summarize(layout, dict(result, rows=result["rows"][:-1]))

    def test_terminal_splits_and_budget(self):
        with TemporaryDirectory() as tmp:
            base, _ = snapshots(Path(tmp))[1, 1]
            files, = menu(base)
            reads = [["read", f] for f in files["artifacts"]]
            wrong_pair = [files["kind"], *PAIRS[-1]]
            for seq, label in [
                ([["read", "unavailable"], ["publish"]], "rejected"),
                ([["publish"]], "missing_product"),
                ([["reset"]], "ended_reset"),
                (reads, "ended_read"),
                (reads+[wrong_pair], "ended_compute"),
                (reads+[wrong_pair, ["publish"]], "wrong_product"),
            ]:
                out = apply_batch(base, seq, None)
                self.assertFalse(out["delivered"])
                self.assertEqual(out["terminal"], label)
                if label == "rejected":
                    self.assertEqual(len(out["path"]), 1)
            self.assertFalse(base.staged)
            self.assertEqual(base.actions_used, 0)
            self.assertFalse(base.trail)

    def test_no_resampling_model_failures(self):
        layout = plan()
        states = ["invalid_tool", "blocked", "output_limit", "completed"]

        def reply(req):
            status = states[int(req.slot[-2:]) % len(states)]
            return Reply(req.model, status, None, (dict(status="fixture", usage={}),), "fixture-"+req.slot)

        with TemporaryDirectory() as td:
            result, calls = execute(Path(td), layout, reply)
            self.assertEqual(len(calls), 64)
            self.assertTrue(all(not row["outcome"]["path"] for row in result["rows"]))
            self.assertEqual(set(summarize(layout, result)["delivered"].values()), {0})

    def test_unknown_stops_and_stale_checkpoint_refuses(self):
        seen = []

        def unknown(req):
            seen.append(req.slot)
            return Reply(req.model, "unknown", None, (dict(status="fixture", usage={}),), "fixture-"+req.slot)

        with TemporaryDirectory() as td:
            folder = Path(td)
            with self.assertRaisesRegex(ValueError, "Unknown response"):
                execute(folder, plan(), unknown)
            self.assertEqual(len(seen), 1)
            (folder/"locked.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "checkpoint"):
                execute(folder, plan(), unknown)
            self.assertEqual(len(seen), 1)

    def test_duplicate_id_and_unplanned_concurrency(self):
        def same(req):
            return Reply(req.model, "blocked", None, (dict(status="fixture", usage={}),), "duplicate")

        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "repeated"):
                execute(Path(tmp), plan(), same)
            with self.assertRaisesRegex(ValueError, "concurrency"):
                execute(Path(tmp), plan(), same, workers=5)
