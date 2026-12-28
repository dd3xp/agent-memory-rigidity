"""Interrupt the v65 trial locally with a synthetic clock and no network."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from research.build_reuse import canonical, digest
from rigidity_benchmark import rollup_cue_interrupted as cold
from rigidity_benchmark import rollup_cue_ledger as full
from rigidity_benchmark import rollup_cue_trial as trial
from rigidity_benchmark.durable_native import InfrastructurePause, utc
from rigidity_benchmark.runner import save
from tests.test_awm64_interrupted import Clock
from tests.test_awm64_join import ToySender
from tests.test_rollup_cue_trial import simulate, source_fixture


TIMEOUT = None, {}, b"", "TimeoutError"
BUSY = 429, {"Retry-After": "2"}, b"", None


def inventory(root):
    return {p.relative_to(root): digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()}


class InterruptedCueTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = source_fixture()
        cls.batch = trial.prepare(cls.source)

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.clock = Clock()
        self.start = self.clock()
        self.slot = self.batch.jobs[0][0].slot

    def boundary(self, intents=1, receipts=1, terminals=0, checkpoints=0):
        return cold.Stop(self.clock()+1, 1, intents, receipts, terminals, checkpoints)

    def inspect(self, stop, root=None):
        with patch.object(cold, "prepare", return_value=self.batch):
            return cold.inspect_interruption(root or self.root, self.source, self.batch.binding, stop=stop)

    def start_partial(self, sender, root=None):
        root = root or self.root
        save(root/"suite"/trial.LANE/"binding.json", self.batch.binding)
        return trial._Sender(root, self.batch, "https://fixture.invalid", "fixture",
                             sender, self.clock, self.clock.sleep)

    def pause(self, *responses, root=None):
        replies = iter(responses)
        adapter = self.start_partial(lambda *args: next(replies), root)
        with self.assertRaises(InfrastructurePause):
            adapter(self.batch.jobs[0][0])
        self.assertEqual(adapter.spent, len(responses))

    def test_full_adapter_prefix_then_known_retry_then_timeout(self):
        replies = ToySender("new-", initial_retry=True)

        def sender(*args):
            if replies.n == 3:
                replies.n += 1
                return BUSY
            if replies.n == 4:
                return TIMEOUT
            return replies(*args)

        with self.assertRaises(InfrastructurePause):
            simulate(self.root, self.source, self.batch.binding, sender, self.clock)
        before = inventory(self.root)
        stop = self.boundary(5, 5, 2, 2)
        with (patch.object(full, "aggregate", side_effect=AssertionError),
              patch.object(full, "mirrors", side_effect=AssertionError)):
            report = cold.inspect_interruption(self.root, self.source, self.batch.binding, stop=stop)
            with self.assertRaises(ValueError):
                full.reconstruct(self.root, self.source, self.batch.binding, closed_unix=stop.closed_unix)
        self.assertEqual(before, inventory(self.root))
        self.assertEqual(report["state"], "no_http_status")
        self.assertEqual((report["checkpointed"], report["issued_uncommitted"], report["unissued"]),
                         (2, 1, 765))
        self.assertEqual((report["budget_debits"], report["repeat_intents"]), (5, 2))
        self.assertEqual(report["complete_http_errors"], {429: 2})
        self.assertEqual(report["recorded_attempts"]["tokens"]["output_tokens"],
                         dict(reported=22, unknown=3))
        self.assertFalse({"science", "descriptive_mirrors", "rows", "responses"} & report.keys())

    def test_identical_status_different_read_boundary(self):
        for i, (reply, state) in enumerate((
            ((503, {}, b"", None), "retryable_http_stop"),
            ((503, {}, b"part", "IncompleteRead"), "incomplete_read"),
            ((401, {}, b"error", None), "other_http_stop"),
            ((200, {}, b"{", None), "unusable_reply"),
            ((200, {}, b"{", "TimeoutError"), "incomplete_read"),
            (TIMEOUT, "no_http_status"),
        )):
            with self.subTest(state=state):
                root = self.root/str(i)
                adapter = self.start_partial(lambda *args: reply, root)
                adapter.sleep = lambda seconds: self._stop()
                with self.assertRaises(InfrastructurePause):
                    adapter(self.batch.jobs[0][0])
                report = self.inspect(self.boundary(), root)
                self.assertEqual(report["state"], state)
                self.assertEqual(report["complete_http_errors"],
                                 {reply[0]: 1} if state.endswith("http_stop") else {})
                self.assertEqual(report["recorded_attempts"]["tokens"]["input_tokens"],
                                 dict(reported=None, unknown=1))

    @staticmethod
    def _stop(*args):
        raise InfrastructurePause("Synthetic exit")

    def test_future_work_reserved_even_at_recovery_exhaustion(self):
        self.pause(*([BUSY]*73))
        report = self.inspect(self.boundary(73, 73))
        self.assertEqual((report["unissued"], report["repeat_intents"]), (767, 72))
        self.assertEqual(report["complete_http_errors"], {429: 73})
        with self.assertRaisesRegex(ValueError, "reserved"):
            self.inspect(self.boundary(74, 73))

    def test_debit_unmatched_intent_without_asserting_delivery(self):
        for i, raw in enumerate((False, True)):
            with self.subTest(raw=raw):
                root = self.root/str(i)
                adapter = self.start_partial(self._stop, root)
                with self.assertRaises(InfrastructurePause):
                    adapter(self.batch.jobs[0][0])
                if raw:
                    (root/"attempts"/f"{self.slot}.attempt-1.response").write_bytes(b"fixture")
                report = self.inspect(self.boundary(1, 0), root)
                self.assertEqual(report["state"], "raw_without_receipt" if raw else "intent_without_receipt")
                self.assertEqual((report["unmatched_intents"], report["budget_debits"]), (1, 1))
                self.assertEqual(report["recorded_attempts"]["attempts"], 0)
                self.assertEqual(report["unissued"], 767)
                with self.assertRaises(ValueError):
                    self.inspect(self.boundary(0, 0), root)

    def test_staged_bytes_do_not_imply_dispatch(self):
        adapter = self.start_partial(self._stop)
        for staged in (False, True):
            if staged:
                with patch.object(adapter, "_wait", self._stop), self.assertRaises(InfrastructurePause):
                    adapter(self.batch.jobs[0][0])
            report = self.inspect(self.boundary(0, 0))
            self.assertEqual(report["state"], "between_decisions")
            self.assertEqual((report["unissued"], report["budget_debits"]), (768, 0))

    def test_valid_reply_prior_to_terminal_or_checkpoint_stays_uncommitted(self):
        for i, state in enumerate(("response_without_terminal", "terminal_without_checkpoint")):
            with self.subTest(state=state):
                root = self.root/str(i)
                adapter = self.start_partial(ToySender("new-"), root)
                if i:
                    adapter(self.batch.jobs[0][0])
                else:
                    def write(path, value):
                        if path.parent.name == "results":
                            self._stop()
                        save(path, value)

                    with patch("rigidity_benchmark.durable_native.save", write), self.assertRaises(InfrastructurePause):
                        adapter(self.batch.jobs[0][0])
                report = self.inspect(self.boundary(1, 1, i), root)
                self.assertEqual((report["state"], report["issued_uncommitted"]), (state, 1))
                self.assertEqual(report["recorded_attempts"]["tokens"]["output_tokens"]["reported"], 11)
                self.assertNotIn("science", report)

    def test_rejected_foreign_answers_even_if_provider_body_is_consistent(self):
        adapter = self.start_partial(ToySender("past-formal-116"))
        adapter(self.batch.jobs[0][0])  # Response ID collides with the synthetic prior roster.
        with self.assertRaisesRegex(ValueError, "duplicated"):
            self.inspect(self.boundary(1, 1, 1))

    def test_foreign_or_late_evidence_rejected(self):
        self.pause(TIMEOUT)
        files = self.root/"attempts"
        (files/"old.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Unattributed"):
            self.inspect(self.boundary())

    def test_early_or_unbound_intent_after_retry_rejected(self):
        adapter = self.start_partial(lambda *args: BUSY)
        delegate = adapter.delegate

        def interrupt(*args):
            if adapter.spent > 1:
                self._stop()
            return delegate(*args)

        adapter.delegate = interrupt
        with self.assertRaises(InfrastructurePause):
            adapter(self.batch.jobs[0][0])
        stop = self.boundary(2, 1)
        self.assertEqual(self.inspect(stop)["state"], "intent_without_receipt")
        path = self.root/"attempts"/f"{self.slot}.attempt-2.started"
        stamp = json.loads(path.read_bytes())
        for change in (dict(utc=utc(self.start)), dict(utc=utc(self.clock()+2)), dict(ordinal=3),
                       dict(payload_sha256="wrong")):
            with self.subTest(field=list(change)), self.assertRaises(ValueError):
                path.write_bytes(canonical(dict(stamp, **change))+b"\n")
                self.inspect(stop)

    def test_cannot_issue_after_unknown_or_partial_read_even_with_a_wake_time(self):
        for i, reply in enumerate((TIMEOUT, (503, {}, b"partial", "IncompleteRead"),
                                   (200, {}, b"{", None), (401, {}, b"", None))):
            with self.subTest(status=reply[0]):
                root = self.root/str(i)
                self.pause(reply, root=root)
                base = root/"attempts"/f"{self.slot}.attempt-1.started"
                stamp = json.loads(base.read_bytes())
                self.clock.sleep(120)
                save(root/"attempts"/f"{self.slot}.attempt-2.started",
                     dict(stamp, ordinal=2, utc=utc(self.clock())))
                with self.assertRaisesRegex(ValueError, "uncertain or disallowed"):
                    self.inspect(self.boundary(2, 1), root)

    def test_reject_false_exit_clocks_and_counts(self):
        self.pause(TIMEOUT)
        for change in (dict(exit_code=0), dict(closed_unix=self.start-0.5), dict(checkpoints=768),
                       dict(terminals=True), dict(receipts=2), dict(intents=3), dict(receipts=0)):
            with self.subTest(field=list(change)), self.assertRaises(ValueError):
                self.inspect(replace(self.boundary(), **change))

    def test_wrong_bytes_or_model_on_last_attempt(self):
        self.pause(TIMEOUT)
        with self.assertRaisesRegex(ValueError, "Changed terminal request"):
            a = self.root/"requests"/(self.slot+".body")
            original = a.read_bytes()
            a.write_bytes(original+b" ")
            self.inspect(self.boundary())
        a.write_bytes(original)
        meta = self.root/"attempts"/f"{self.slot}.attempt-1.json"
        meta.write_bytes(canonical(dict(json.loads(meta.read_bytes()), model="other"))+b"\n")
        with self.assertRaisesRegex(ValueError, "Unbound physical"):
            self.inspect(self.boundary())
