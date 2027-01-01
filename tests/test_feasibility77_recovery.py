"""Inject transport failures with a fake clock and a local sender, using excluded v77 fixtures."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from research.feasibility77_recovery import Boundary, count_environment, inspect_slot, retry_ready
from research.feasibility77_replay import reconstruct
from research.rehearse_feasibility77 import simulate
from rigidity_benchmark import feasibility77_design as design
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark.durable_native import DurableNative, InfrastructurePause
from rigidity_benchmark.structure72_request import schema


class Interrupted(Exception):
    pass


class Offline(DurableNative):
    def __init__(self, root, req, answers):
        super().__init__(root, {req.slot: {"model": req.model}}, {"google": "local"}, {"google": None},
                         sender=self.local, clock=lambda: self.now, sleeper=self.advance)
        self.answers = iter(answers)
        self.calls = []
        self.now = 1700000000.

    def advance(self, seconds):
        self.now += seconds

    def local(self, url, data, key, kind):
        if key is not None or not url.startswith("local/") or kind != "google":
            raise AssertionError("Only local fixtures")
        self.calls.append((self.now, data))
        result = next(self.answers)
        if result == "interrupt":
            raise Interrupted
        return result

    def retry_after(self, provider, headers, ordinal):
        if provider.get("error") == "http":
            return super().retry_after(provider, headers, ordinal)
        return None


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures = {}
        for domain in design.FIELDS:
            family = design.make_family(domain, design.FIXTURE_SEED, 1)
            episodes, records = simulate(domain, family, 1)
            requests = pairs.paired(domain, family["tests"][0][0], episodes, None,
                                    dict(facts="formal-0193", self="formal-0194"))
            cls.fixtures[domain] = family, records, requests

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.req = self.fixtures["route"][2]["facts"]

    def answered(self, req):
        call = dict(name=schema(req.content["operation"])["name"], args=dict(order=list("ABCD")))
        content = dict(parts=[dict(functionCall=call)])
        return (200, {}, canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                                       responseId=req.slot, modelVersion=req.model)), None)

    def test_ambiguous_or_rejected_sends_do_not_retry(self):
        for code, raw, failure, expected in ((None, b"", "RemoteDisconnected", "unknown"),
                                              (None, b"", "TimeoutError", "unknown"),
                                              (200, b"{", None, "unknown"),
                                              (403, b"{}", None, "review"),
                                              (400, b"{}", None, "review")):
            root = self.folder / str(failure or code)
            rpc = Offline(root, self.req, [(code, {}, raw, failure)])
            self.assertRaises(InfrastructurePause, rpc, self.req)
            self.assertEqual(inspect_slot(root, self.req), Boundary(expected, 1))
            self.assertEqual(len(rpc.calls), 1)

    def test_unresolved_intent_is_spent(self):
        rpc = Offline(self.folder, self.req, ["interrupt"])
        self.assertEqual(inspect_slot(self.folder, self.req), Boundary("unsent", 0))
        self.assertRaises(Interrupted, rpc, self.req)
        self.assertEqual(inspect_slot(self.folder, self.req), Boundary("unknown", 1))
        self.assertRaises(InfrastructurePause, rpc, self.req)
        self.assertEqual(len(rpc.calls), 1)

    def test_exact_http_retry_body_wait_and_archived_receipt(self):
        answers = [(x, {"Retry-After": "6"}, b"{}", None) for x in (429, 500, 502, 503, 504)]
        rpc = Offline(self.folder, self.req, [*answers, self.answered(self.req)])
        rpc(self.req)
        self.assertEqual(rpc.calls, [(1700000000. + 7*i, self.req.wire_bytes()) for i in range(6)])
        self.assertEqual(inspect_slot(self.folder, self.req), Boundary("terminal", 6))
        # A matching provider body cannot stand in for another independently assigned answer.
        other = self.fixtures["route"][2]["self"]
        self.assertEqual(other.wire_bytes(), self.req.wire_bytes())
        self.assertEqual(inspect_slot(self.folder, other), Boundary("unsent", 0))
        terminal = self.folder / "results" / (self.req.slot + ".json")
        terminal.rename(self.folder / "held.json")
        self.assertEqual(inspect_slot(self.folder, self.req), Boundary("received", 6))
        attempt = self.folder / "attempts" / (self.req.slot + ".attempt-2.started")
        meta = json.loads(attempt.read_bytes())
        meta["payload_sha256"] = "0"*64
        attempt.write_bytes(canonical(meta))
        self.assertRaises(ValueError, inspect_slot, self.folder, self.req)

    def test_http_error_before_restart_preserves_wait(self):
        rpc = Offline(self.folder, self.req, [(429, {"Retry-After": "150"}, b"{}", None)])
        rpc.wait_budget = 60
        self.assertRaises(InfrastructurePause, rpc, self.req)
        edges = {f"formal-{i:04}": Boundary("unsent", 0) for i in range(1, 705)}
        edges[self.req.slot] = inspect_slot(self.folder, self.req)
        self.assertEqual(edges[self.req.slot], Boundary("backoff", 1, 1700000151.))
        self.assertFalse(retry_ready(edges, self.req.slot, 1700000150.))
        self.assertTrue(retry_ready(edges, self.req.slot, 1700000151.))
        edges["formal-0001"] = Boundary("terminal", 65)
        self.assertFalse(retry_ready(edges, self.req.slot, 1700000151.))

    def test_tampered_deadline_and_response_are_rejected(self):
        rpc = Offline(self.folder, self.req, [(503, {"Retry-After": "7"}, b"{}", None), self.answered(self.req)])
        rpc(self.req)
        path = self.folder / "attempts" / (self.req.slot + ".attempt-1.json")
        meta = json.loads(path.read_bytes())
        meta["retry_at_unix"] -= 5
        path.write_bytes(canonical(meta))
        self.assertRaises(ValueError, inspect_slot, self.folder, self.req)
        meta["retry_at_unix"] += 5
        path.write_bytes(canonical(meta))
        path.with_suffix(".response").write_bytes(b"incorrect")
        self.assertRaises(ValueError, inspect_slot, self.folder, self.req)

    def test_unusable_writing_preserves_both_assignments(self):
        for domain, (family, template, reqs) in self.fixtures.items():
            record = dict(template, workflow=False)
            history, _ = reconstruct(domain, family, record)
            self.assertFalse(history.workflow)
            self.assertEqual(history.practice_deliveries, 2)
            self.assertEqual(len(history.keep + history.switch), 4)
            self.assertNotEqual(reqs["facts"].slot, reqs["self"].slot)
            self.assertEqual(reqs["facts"].wire_bytes(), reqs["self"].wire_bytes())

    def test_retry_cap_cannot_use_omitted_slots(self):
        edges = {f"formal-{i:04}": Boundary("unsent", 0) for i in range(1, 705)}
        edges["formal-0001"] = Boundary("terminal", 65)
        edges["formal-0002"] = Boundary("unknown", 1)
        counts = count_environment(edges)
        self.assertEqual((counts["first"], counts["physical"], counts["remaining_retries"]), (2, 66, 0))
        edges["formal-0002"] = Boundary("terminal", 2)
        self.assertRaises(ValueError, count_environment, edges)
        edges.pop("formal-0002")
        self.assertRaises(ValueError, count_environment, edges)

    def test_missing_practice_cannot_fabricate_facts(self):
        for domain, (family, template, _) in self.fixtures.items():
            for gap in (0, 1):
                records = deepcopy(template)
                records["practice"][gap] = None
                self.assertRaises(ValueError, reconstruct, domain, family, records)
                records["workflow"] = False
                for item in records["tests"]:
                    item["entry"] = None
                if gap == 0:
                    self.assertRaises(ValueError, reconstruct, domain, family, records)
                    records["practice"][1] = None
                history, costs = reconstruct(domain, family, records)
                self.assertEqual(history.practice_deliveries, gap)
                self.assertEqual(costs["practice"].get("delivered", 0), 100*gap)
                self.assertEqual(costs["practice"]["unknown"], 2-gap)
                self.assertEqual(history.keep + history.switch, (("unknown", "unknown"),)*4)
                for arm in ("facts", "self"):
                    self.assertEqual(costs[arm], {"unknown": 4})
                records["tests"][0] = template["tests"][0]
                self.assertRaises(ValueError, reconstruct, domain, family, records)
                records["tests"][0] = dict(template["tests"][0], entry=None)
                records["workflow"] = True
                self.assertRaises(ValueError, reconstruct, domain, family, records)
