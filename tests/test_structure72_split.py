"""Synthetic transport-only interruption. Never invoke an actual provider."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import structure72_split as split, structure72_design as d, structure72_trial as t
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.runner import Reply, save
from rigidity_benchmark.structure72_request import Request

spec = importlib.util.spec_from_file_location("fixtures", Path(__file__).with_name("test_structure72.py"))
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)


def packet(content):
    if content["operation"] == "save_workflow_memory":
        return dict(workflow="Check fees.")
    if content["operation"] == "induce_workflows":
        return dict(workflows=[dict(goal="delivery", steps=[dict(state="ready", action="send")])])
    fees = d.feasible("route", content["job"])
    return fixtures.answer("route", min(fees, key=fees.get))


def parent(folder):
    plan = d.build(split.CELL)
    before = folder / "before"
    save(before / "suite/allocation.json", plan)
    attempts = []

    def fake(url, body, key, kind):
        attempts.append(body)
        if len(attempts) == 49:
            return None, {}, b"", "TimeoutError"
        content = json.loads(json.loads(body)["contents"][0]["parts"][0]["text"])
        req = Request(str(len(attempts)), plan["model"], content)
        return 200, {}, fixtures.native(req, packet(content)), None

    client = t.LimitedNative(before / "rpc", plan, {"google": "https://example.invalid"}, {"google": "x"},
                             sender=fake)
    for g in plan["groups"][:12]:
        h = t.learn(g, plan["model"], client, [])
        save(before / "suite" / f"history-{g['owner']:02}.json", h)
    try:
        t.learn(plan["groups"][12], plan["model"], client, [])
    except InfrastructurePause:
        if len(attempts) == 49:
            return split.file_digest(before)
    raise AssertionError("Did not reproduce interruption")


class Gap(unittest.TestCase):
    def test_unopened_and_replay(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            pin = parent(root)
            seen = []

            def fake(req):
                seen.append(req.slot)
                raw = fixtures.native(req, packet(req.content))
                result = req.decode_response(req.kind, raw)
                return Reply(req.model, "completed", result["response"], ({},), req.slot, None)

            report = split.run(root, pin, fake)
            known, missing, allowed = split.partition(d.build(split.CELL))
            self.assertEqual(set(seen), set(allowed))
            self.assertEqual(len(seen), 1068)
            self.assertEqual(seen[0], "formal-0469")
            self.assertFalse((known | missing).intersection(seen))
            self.assertEqual(len(report["rows"]), 992)
            self.assertNotIn(13, [r["owner"] for r in report["rows"]])
            self.assertEqual(split.file_digest(root / "before"), pin)

    def test_no_reuse_or_replacement(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            pin = parent(root)
            (root / "before/rpc/results/formal-0433.json").write_bytes(b"{}")
            for attempted_pin in (pin, split.file_digest(root / "before")):
                with self.assertRaises(ValueError):
                    split.run(root, attempted_pin, lambda _: self.fail("No paid call allowed"))
        with self.assertRaises(ValueError):
            split.partition(d.build("g35-route"))


if __name__ == "__main__":
    unittest.main()
