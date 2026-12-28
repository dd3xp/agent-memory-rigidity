"""Third-window qualification with synthetic data, a fake clock and no live route."""

from io import BytesIO
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from rigidity_benchmark import awm64_unopened as first
from rigidity_benchmark import awm64_remaining as current
from rigidity_benchmark import awm64_wait as wait
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark.durable_native import InfrastructurePause
from tests.test_awm64_interrupted import Clock
from tests.test_awm64_join import ToySender, prior


class Response(BytesIO):
    status = 200
    headers = {"Content-Type": "application/json"}


class ReceiverTests(TestCase):
    def test_slow_success_retains_body_and_deadline(self):
        url = f"https://fixture.invalid/models/{current.MODEL}:generateContent"
        timer = Clock()

        def slow(req, timeout):
            self.assertEqual((req.data, timeout, req.get_method()), (b"unchanged", 900, "POST"))
            timer.sleep(420)
            return Response(b"ok")

        with patch.object(wait, "monotonic", timer), patch.object(wait.request, "build_opener") as op:
            op.return_value.open.side_effect = slow
            self.assertEqual(wait.send(url, b"unchanged", "fixture", "google"),
                             (200, Response.headers, b"ok", None))
            op.return_value.open.assert_called_once()
            with self.assertRaises(ValueError):
                wait.send(url.replace("https:", "http:"), b"unchanged", "fixture", "google")

    def test_hard_boundary_and_partial_read(self):
        timer = Clock()

        class SlowBody(Response):
            def read1(self, n):
                timer.sleep(480)
                return super().read1(2)

        with patch.object(wait.request, "build_opener") as op:
            op.return_value.open.return_value = SlowBody(b"1234")
            reply = wait._receive(op.return_value, None, 900, timer)
        self.assertEqual(reply, (200, Response.headers, b"12", "TimeoutError"))

    def test_wall_clock_stops_a_stalled_connection(self):
        from time import monotonic
        gate = Event()
        with patch.object(wait.request, "build_opener") as op:
            op.return_value.open.side_effect = lambda req, timeout: gate.wait(3) and Response(b"late")
            try:
                self.assertEqual(wait._receive(op.return_value, None, 0.04, monotonic),
                                 (None, {}, b"", "TimeoutError"))
            finally:
                gate.set()

    def test_explicit_throttle_preserved(self):
        with patch.object(wait.request, "build_opener") as op:
            op.return_value.open.side_effect = HTTPError("https://fixture.invalid", 429, "wait",
                                                         {"Retry-After": "41"}, BytesIO(b"limited"))
            reply = wait._receive(op.return_value, None, 900, Clock())
        self.assertEqual(reply, (429, {"Retry-After": "41"}, b"limited", None))


class WindowTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = build("b"*64)
        with TemporaryDirectory() as tmp:
            cls.parent = prior(Path(tmp), cls.plan)
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.prev = Path(tmp.name)
        timer = Clock()
        timer.sleep(11)
        toy = ToySender("second")

        def interrupted(*args):
            if toy.n == 2:
                return None, {}, b"", "TimeoutError"
            return toy(*args)

        try:
            first.run_once(cls.prev, cls.plan, cls.parent, first.boundary(cls.plan, cls.parent),
                           route="https://fixture.invalid", key="fixture", sender=interrupted,
                           clock=timer, sleep=timer.sleep)
        except InfrastructurePause:
            pass
        else:
            raise AssertionError("The second fixture must stop")
        cls.end = timer() + 1
        cls.pin = current.boundary(cls.plan, cls.parent, cls.prev, cls.end)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.clock = Clock()
        self.clock.seconds = self.end + 1

    def dispatch(self, sender, expected=None):
        return current.run_once(self.root, self.plan, self.parent, self.prev, self.end, expected or self.pin,
                                route="https://fixture.invalid", key="fixture", sender=sender,
                                clock=self.clock, sleep=self.clock.sleep)

    def test_all_remaining_and_one_recognized_retry(self):
        bodies = []
        toy = ToySender("third", initial_retry=True)

        def send(*args):
            if toy.n < 2:
                bodies.append((self.clock(), args[1]))
            return toy(*args)

        result = self.dispatch(send)
        self.assertEqual((result["attempts"], result["evaluations"]), (1014, 1013))
        self.assertEqual(bodies[0][1], bodies[1][1])
        self.assertGreaterEqual(bodies[1][0] - bodies[0][0], 3)
        joined = current.reconcile(self.plan, self.parent, self.prev, self.end, self.root, self.pin)
        self.assertEqual(joined["periods"]["period_counts"], [7, 2, 1013])
        self.assertEqual(joined["costs"]["main31"]["attempts"], 1153)
        self.assertEqual((joined["observed"], joined["unknown"]), (1022, 2))
        self.assertFalse(joined["complete_batch"])
        self.assertTrue(all(not (self.root/"requests"/(s+".json")).exists() for s in self.pin["gaps"]))

    def test_ambiguous_delivery_aborts_permanently(self):
        with self.assertRaises(InfrastructurePause):
            self.dispatch(lambda *args: (None, {}, b"", "TimeoutError"))
        with self.assertRaisesRegex(ValueError, "claimed"):
            self.dispatch(lambda *args: self.fail("Second intent"))
        self.assertEqual(len(list((self.root/"attempts").glob("*.started"))), 1)

    def test_incomplete_read_cannot_schedule_a_resend(self):
        with self.assertRaises(InfrastructurePause):
            self.dispatch(lambda *args: (200, {}, b"{", "TimeoutError"))
        self.assertEqual(len(list((self.root/"attempts").glob("*.started"))), 1)

    def test_duplicate_provider_identity_not_adopted(self):
        with self.assertRaisesRegex(ValueError, "Reused provider"):
            self.dispatch(ToySender("second"))
        self.assertEqual(len(list((self.root/"attempts").glob("*.started"))), 1)

    def test_order_and_budget_frozen(self):
        for changed in (dict(physical_left=1142), dict(ordered_inputs="c"*64), dict(gaps=[])):
            with self.assertRaisesRegex(ValueError, "Changed continuation"):
                self.dispatch(lambda *args: self.fail("Unbound send"), {**self.pin, **changed})
        self.assertFalse((self.root/"suite").exists())

    def test_clock_and_extraneous_intent(self):
        self.clock.seconds = self.end
        with self.assertRaisesRegex(ValueError, "clock"):
            self.dispatch(lambda *args: self.fail("Clock"))
        with self.assertRaisesRegex(ValueError, "exit time"):
            current.boundary(self.plan, self.parent, self.prev, self.parent.closed_unix)
        other = copytree(self.prev, self.root/"extra")
        (other/"attempts/foreign.started").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "Unattributed"):
            current.boundary(self.plan, self.parent, other, self.end)

    def test_exhausted_retry_reserve(self):
        with self.assertRaisesRegex(InfrastructurePause, "retry allowance"):
            self.dispatch(lambda *args: (429, {"Retry-After": "1"}, b"", None))
        self.assertEqual(len(list((self.root/"attempts").glob("*.started"))), 129)
