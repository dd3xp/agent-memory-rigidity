"""Synthetic ledger pairs. No external requests or model evidence are used."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark import awm64_design as design, awm64_trial as trial
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_join import Original, _binding, _settle, reconcile
from rigidity_benchmark.awm64_roster import audit
from rigidity_benchmark.cross_model import save_same
from rigidity_benchmark.durable_native import DurableNative, InfrastructurePause
from rigidity_benchmark.price44_trial import decide
from tests.test_awm64 import fake_sender
from tests.test_awm64_interrupted import Clock, simulate_timeout


class ToySender:
    def __init__(self, label, initial_retry=False):
        self.label = label
        self.initial_retry = initial_retry
        self.n = 0

    def __call__(self, *args):
        self.n += 1
        if self.initial_retry and self.n == 1:
            return 429, {"Retry-After": "2"}, b"", None
        status, headers, raw, error = fake_sender(*args)
        reply = json.loads(raw)
        reply.update(responseId=self.label+str(self.n),
                     usageMetadata=dict(promptTokenCount=10, candidatesTokenCount=7, thoughtsTokenCount=4))
        return status, headers, canonical(reply), error


def prior(root, plan):
    groups = plan["main31"]
    adapter = simulate_timeout(root, plan, "main31", 7, ToySender("before"))
    try:
        trial.lane_run(root/"suite", "main31", groups, adapter)
    except InfrastructurePause:
        pass
    else:
        raise AssertionError("Fixture did not stop")
    archive = {p.relative_to(root).as_posix(): p.read_bytes()
               for p in root.rglob("*") if p.is_file()}
    slots = [row["slot"] for _, row in schedule(groups)]
    part = dict(unknown=slots[7:8], unopened=slots[8:])
    counts = dict(
        main31=dict(resolved=135, unresolved=1, physical=136, evaluations=7, histories=32, unopened=1016),
        main35=dict(resolved=1152, unresolved=0, physical=1153, evaluations=1024, histories=32, unopened=0),
        fee=dict(resolved=200, unresolved=0, physical=200, evaluations=80, histories=8, unopened=0),
    )
    items = tuple(archive)
    census = audit(plan, "main31", counts, part, items, archive.__getitem__)
    key = digest(canonical({p: digest(b) for p, b in archive.items()}))
    return Original(key, Clock().seconds + 10, counts, part, census, items, archive.__getitem__)


def simulate(root, plan, parent):
    info = _binding(parent, plan)
    timer = Clock()
    timer.sleep(11)
    slots = design.allowed_slots(plan)
    adapter = DurableNative(root, {s: slots[s] for s in parent.partition["unopened"]},
                            {"google": "https://fixture.invalid"}, {"google": "fixture"},
                            sender=ToySender("after", initial_retry=True), clock=timer, sleeper=timer.sleep)
    prefix = root/"suite/main31"
    save_same(prefix/"binding.json", info)
    groups = plan["main31"]
    histories = [json.loads(parent.read(f"suite/main31/history-{g['owner']:02}.json")) for g in groups]
    for start in range(0, 32, 4):
        for g, history in zip(groups, histories, strict=True):
            for r in g["sequence"][start:start+4]:
                if r["slot"] not in adapter.allowed:
                    continue
                req, _ = trial.heldout(g, history, r, design.MODELS["main31"])
                result = decide(adapter, req, [])
                save_same(prefix/(req.slot+".json"), dict(owner=g["owner"], slot=req.slot, result=result))


class JoinTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("b"*64)
        with TemporaryDirectory() as raw:
            cls.original = prior(Path(raw), cls.plan)
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        simulate(cls.root, cls.plan, cls.original)

    def test_replay_is_read_only_and_keeps_the_unresolved_position(self):
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}
        checks = reconcile(self.plan, self.original, self.root)
        after = {p: p.stat().st_mtime_ns for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)
        self.assertFalse(checks["dispatch_allowed"])
        self.assertFalse(checks["complete_batch"])
        self.assertEqual(checks["panel"]["periods"], dict(original=7, later=1016))
        self.assertEqual(checks["panel"]["bounds"]["observed"], 1023)
        costs = checks["costs"]
        self.assertEqual((costs["terminal"], costs["unresolved"], costs["unopened"]), (1151, 1, 0))
        self.assertEqual(costs["combined_batch_physical"], 1489+1017)
        self.assertEqual(costs["extension_retries"]["attempts"], 1)
        all_sends = costs["physical_by_model"]
        self.assertEqual(all_sends["attempts"], 1153)
        for name, unit in (("input", 10), ("output", 11), ("reasoning", 4)):
            self.assertEqual(all_sends["tokens"][name+"_tokens"], dict(reported=1151*unit, unknown=2))
        self.assertNotIn("formal-", json.dumps(checks))
        self.assertNotIn(self.original.source, json.dumps(checks))

    def test_parent_link_and_late_parent_rejected(self):
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            reconcile(self.plan, replace(self.original, source="9"*64), self.root)
        with self.assertRaisesRegex(ValueError, "after parent closure"):
            reconcile(self.plan, replace(self.original, closed_unix=1), self.root)

    def test_cannot_copy_a_timeout_or_an_acquisition_to_later_evidence(self):
        for slot in [*self.original.partition["unknown"], self.plan["main31"][0]["practice"][0]]:
            name = f"attempts/{slot}.attempt-1.started"
            extra = self.root/name
            with extra.open("xb") as f:
                f.write(self.original.read(name))
            try:
                with self.assertRaisesRegex(ValueError, "Unattributed"):
                    reconcile(self.plan, self.original, self.root)
            finally:
                extra.unlink()

    def test_changed_first_request_is_rejected(self):
        slot = self.original.partition["unopened"][0]
        name = self.root/f"requests/{slot}.body"
        before = name.read_bytes()
        try:
            name.write_bytes(before+b" ")
            with self.assertRaisesRegex(ValueError, "bytes differ"):
                reconcile(self.plan, self.original, self.root)
        finally:
            name.write_bytes(before)

    def test_expected_post_exit_order_is_required(self):
        late = replace(self.original, closed_unix=self.original.closed_unix+10)
        name = self.root/"suite/main31/binding.json"
        raw = name.read_bytes()
        try:
            name.write_bytes(canonical(_binding(late, self.plan))+b"\n")
            with self.assertRaisesRegex(ValueError, "clock"):
                reconcile(self.plan, late, self.root)
        finally:
            name.write_bytes(raw)


class AccountingTest(TestCase):
    def setUp(self):
        self.budget = dict(lane_logical_left=1016, lane_physical_left=1144, batch_physical_spent=1489)
        self.ids = {str(i) for i in range(135)}
        self.prior = [self.event(i) for i in range(136)]
        self.later = [dict(response_id=str(i), physical_attempts=[self.event(i)]) for i in range(136, 1152)]

    @staticmethod
    def event(i):
        return dict(receipt_sha256=digest(str(i).encode()),
                    usage=dict(input_tokens=None, output_tokens=None, reasoning_tokens=None))

    def settle(self):
        return _settle(self.budget, self.prior, self.ids, self.later)

    def test_last_allowed_physical_attempt_and_one_too_many(self):
        self.later[0]["physical_attempts"][:0] = [self.event(i) for i in range(1152, 1280)]
        costs = self.settle()
        self.assertEqual(costs["physical_by_model"]["attempts"], 1280)
        self.assertIsNone(costs["physical_by_model"]["tokens"]["input_tokens"]["reported"])
        self.later[0]["physical_attempts"].insert(0, self.event(1280))
        with self.assertRaisesRegex(ValueError, "physical budget"):
            self.settle()

    def test_duplicate_attempt_or_response_across_periods(self):
        self.later[1]["response_id"] = "134"
        with self.assertRaisesRegex(ValueError, "Repeated extension"):
            self.settle()
        self.later[1]["response_id"] = self.later[-1]["response_id"]
        with self.assertRaisesRegex(ValueError, "Repeated extension"):
            self.settle()
        self.later[1]["response_id"] = "137"
        self.later[1]["physical_attempts"][0] = self.prior[-1]
        with self.assertRaisesRegex(ValueError, "Reused attempt"):
            self.settle()
