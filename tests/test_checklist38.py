from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.checklist37_design import allowed_slots as old_slots
from rigidity_benchmark.checklist38_check import fixtures, scripted
from rigidity_benchmark.checklist38_design import (
    READER, WRITER, allowed_slots, bounded_sender, check_plan, original, plan,
)
from rigidity_benchmark.checklist38_trial import execute, prepare
from rigidity_benchmark.runner import Reply


class TransferAllocation(TestCase):
    def test_complete_old_and_new_assignment(self):
        old = old_slots(original())
        new = allowed_slots(plan())
        self.assertEqual(len(new), 128)
        self.assertTrue(set(new).isdisjoint(old))
        self.assertEqual({row["source_slot"] for row in new.values()}, set(old))
        for item in new.values():
            src = old[item["source_slot"]]
            self.assertEqual((src["model"], item["model"]), (WRITER, READER))
            self.assertEqual(item["source_scene"], src["scene"])
            for key in set(src) - {"scene", "window", "model"}:
                self.assertEqual(item[key], src[key])

    def test_refuse_tampered_assignment(self):
        for key in ("source_slot", "width", "examples", "arm", "window", "writer", "reference"):
            value = plan()
            value["schedule"][2]["sequence"][7][key] = None
            with self.assertRaises(ValueError):
                check_plan(value)
        value = plan()
        value["draws"]["o_bits"] ^= 1
        with self.assertRaises(ValueError):
            allowed_slots(value)

    def test_stop_at_exact_physical_cap(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            _, bound, _ = prepare(root/"pair", plan(), fixtures(root/"history"))
        calls = []
        send = bounded_sender(lambda *x: calls.append(x[3]), bound)
        url = "https://example.invalid/v1/responses"
        data = bound["formal-5001"].wire_bytes()
        for route, body, kind in ((url, data, "google"), (url, data+b" ", "responses"),
                                  (url+"/other", data, "responses")):
            with self.assertRaises(ValueError):
                send(route, body, "", kind)
        for _ in range(144):
            send(url, data, "", "responses")
        with self.assertRaises(RuntimeError):
            send(url, data, "", "responses")
        self.assertEqual(calls, ["responses"]*144)

    def test_unknown_high_stops_before_any_further_decision(self):
        seen = []

        def unexpected(req):
            seen.append(req.slot)
            reply = scripted(req)
            return Reply(req.model, reply.status, reply.text, reply.attempts, reply.response_id, None)

        with TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaisesRegex(ValueError, "effort"):
                execute(root/"suite", plan(), unexpected, histories=fixtures(root/"history"))
        self.assertEqual(seen, ["formal-5001"])
