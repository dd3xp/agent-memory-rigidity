"""Only injected tools and physical files in a temporary directory."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.acquisition_control import commands
from rigidity_benchmark.acquisition_design import plan, snapshots
from rigidity_benchmark.acquisition_graph import GOALS, encode, trace
from rigidity_benchmark.acquisition_public import comparisons, cost, invalid_reason, project, reconstruct
from rigidity_benchmark.acquisition_trial import allowed_slots, apply_batch, execute
from rigidity_benchmark.durable_native import DurableNative
from rigidity_benchmark.semantic_design import MAX_ACTIONS
from rigidity_benchmark.split_release import PAIRS, PACKET_BYTES, PAIR_FEE
from rigidity_benchmark.split_tools import INSPECT, SKIP
from tests.test_acquisition_trial import synthetic_sender


class PublicGraph(unittest.TestCase):
    def test_physical_controls(self):
        with TemporaryDirectory() as tmp:
            states = snapshots(Path(tmp))
            for item in plan()["schedule"][::4]:
                h, i = item["owner"], item["episode"]
                task, _ = states[h, i]
                def check(batch, reason=None):
                    action = dict(slot=item["slot"], batch=encode(h, i, batch), rejection=reason)
                    path = trace(item, action)
                    out = apply_batch(task, batch, "invalid_response" if reason else None)
                    self.assertEqual(path["outcome"], out)
                    return path
                for k, pair in enumerate(PAIRS):
                    batch = commands(task, pair)
                    path = check(batch)
                    self.assertEqual(path["outcome"]["delivered"], k == GOALS[h])
                    self.assertEqual(path["excess"], 0 if k == GOALS[h] else None)
                    for n in range(1, 4):
                        check(batch[:n])
                seq = commands(task, PAIRS[GOALS[h]])
                self.assertEqual(check(seq[:1]+seq)["excess"], PACKET_BYTES)
                self.assertEqual(check(seq[:1]+[["reset"]]+seq)["excess"], PACKET_BYTES)
                self.assertEqual(check(seq[:3]+seq[2:])["excess"], PAIR_FEE)
                self.assertEqual(check(seq[2:])["unexecuted"], 1)
                check(seq[:2]+seq[3:])
                check(seq[:3]+seq[:1]+seq[3:])
                self.assertIsNone(check([["reset"]]*(MAX_ACTIONS-int(item["inspected"])))["path"][-1]["after"])
                self.assertEqual(encode(h, i, [["read", "invented"]]), ["unlisted"])
                self.assertEqual(check([["read", "invented"]]+seq)["unexecuted"], 4)
                check([], "invalid_tool")
                for bad in (["reset"]*(MAX_ACTIONS+1), ["other"], ["publish","reset"]):
                    with self.assertRaises(ValueError):
                        trace(item, dict(slot=item["slot"], batch=bad, rejection=None))

    def test_structured_identification(self):
        def raw(part):
            return canonical(dict(candidates=[dict(finishReason="STOP", content=dict(parts=[part]))]))
        for op in (INSPECT, SKIP):
            self.assertEqual(invalid_reason(raw(dict(text=op))), "invalid_tool")
            self.assertEqual(invalid_reason(raw(dict(functionCall=dict(name=op, args={})))), "lookup_in_final")
            cmd = dict(name="execute", args=dict(actions=[op, "publish"]))
            self.assertEqual(invalid_reason(raw(dict(functionCall=cmd))), "lookup_in_final")

    def test_public_boundary(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            layout = plan()
            live = DurableNative(root, allowed_slots(layout), {"google":"unused"}, {"google":"fixture"},
                                 sender=synthetic_sender)
            result, audit = execute(root/"suite", layout, live, workers=4)
            finite, ledger = project(layout, result, audit, lambda _: b"")
            rows, paths = reconstruct(layout, finite, ledger)
            self.assertEqual(len(paths), 64)
            self.assertEqual(cost(rows, ledger)["all"]["retried_decisions"], 0)
            stats = comparisons(layout, rows)
            self.assertEqual(set(stats["delivered"].values()), {7})
            self.assertEqual(stats["registered"]["ties"], 16)
            self.assertEqual(sum(r["efficient"] for r in rows), 28)
            self.assertNotIn(b"fixture", canonical(ledger))
            for changed in ("receipt", "identity", "tokens"):
                charges = deepcopy(ledger)
                if changed == "receipt":
                    charges[1]["physical_attempts"] = charges[0]["physical_attempts"]
                elif changed == "identity":
                    charges[0]["response"] = "unnecessary"
                else:
                    charges[0]["physical_attempts"][0]["usage"]["input_tokens"] = -1
                with self.assertRaises(ValueError):
                    reconstruct(layout, finite, charges)
            result["rows"][0]["outcome"]["incremental_work"] += 1
            with self.assertRaises(ValueError):
                project(layout, result, audit, lambda _: b"")
