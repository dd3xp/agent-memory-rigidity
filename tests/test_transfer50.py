from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import transfer50_trial as trial
from rigidity_benchmark.transfer50_design import ATTEMPT_CAP, CAP, lock
from rigidity_benchmark.transfer50_score import summarize


class FrozenTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = trial.original.build("13"*32)
        cls.inputs = trial.fixture(cls.plan)
        cls.pin = cls.inputs[-1]
        with TemporaryDirectory() as tmp:
            report, cls.audit = trial.execute(Path(tmp)/"data", cls.plan, trial.scripted, *cls.inputs)
        cls.rows = report["rows"]

    def test_full_stable_and_changed(self):
        out = summarize(self.plan, *self.inputs, self.rows)
        self.assertEqual([0, 0], out["ranges"]["difference"]["slope"])
        self.assertEqual(out["stable"]["net_old"], [0]*4)
        self.assertEqual(out["changed"]["net_old"], [6]*4)
        self.assertEqual(out["changed"]["slope"]["tied"], 6)
        self.assertTrue(all(c["paired"]["total"] == 72*c["changed"] for c in out["cells"]))

    def test_half_pair_never_replayed_or_completed_as_zero(self):
        seen = []

        def stop(req):
            seen.append(req.slot)
            if len(seen) == 16:
                raise ConnectionError("unknown")
            return trial.scripted(req)

        with TemporaryDirectory() as tmp:
            d = Path(tmp)/"experiment"
            with self.assertRaises(ConnectionError):
                trial.execute(d, self.plan, stop, *self.inputs)
            self.assertEqual(seen, self.pin["order"][:16])
            self.assertEqual(len(list(d.glob("formal-*.json"))), 15)
            with self.assertRaises(FileExistsError):
                trial.execute(d, self.plan, stop, *self.inputs)
            self.assertEqual(len(seen), 16)
        out = summarize(self.plan, *self.inputs, self.rows[:15])
        self.assertEqual((out["pairs"], out["unmatched"]), (7, 1))
        self.assertFalse(out["complete"])
        self.assertNotIn("cells", out)
        self.assertEqual(out["ranges"]["observed"], 15)
        for name in ("changed", "stable"):
            a, b = out["ranges"][name]["slope"]
            self.assertLessEqual(a, 0)
            self.assertGreaterEqual(b, 0)

    def test_no_writing_back_missing_evidence_in_replay(self):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)/"experiment"
            d.mkdir()
            with self.assertRaises(FileNotFoundError):
                trial.execute(d, self.plan, trial.scripted, *self.inputs, replay=True)
            self.assertFalse(list(d.iterdir()))

    def test_prior_response_cannot_be_reused(self):
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            trial.execute(Path(tmp)/"experiment", self.plan, trial.scripted, *self.inputs,
                          prior_ids={self.audit[0]["response_id"]})

    def test_changed_lock_fails_before_any_request(self):
        h, bits, earlier, pin = deepcopy(self.inputs)
        bits[0] ^= 1
        with TemporaryDirectory() as tmp:
            d = Path(tmp)/"experiment"
            with self.assertRaises(ValueError):
                trial.execute(d, self.plan, self.fail, h, bits, earlier, pin)
            self.assertFalse(d.exists())

    def test_no_extrapolation_from_bad_order_or_cost(self):
        for field in ("position", "arm", "cost"):
            rows = deepcopy(self.rows[:1])
            if field == "cost":
                rows[0]["outcome"]["cost"] += 1
            else:
                rows[0][field] = None
            with self.assertRaises(ValueError):
                summarize(self.plan, *self.inputs, rows)
        with self.assertRaises(ValueError):
            summarize(self.plan, *self.inputs, self.rows[:2][::-1])

    def test_cap_includes_all_send_attempts(self):
        requests, _ = lock(self.plan, *self.inputs[:-1])
        self.assertEqual(len(requests), CAP)
        body = next(iter(requests.values())).wire_bytes()
        sent = []
        sender = trial.bounded_sender(lambda *_: sent.append(1))
        for _ in range(ATTEMPT_CAP):
            sender(None, body, None, "google")
        with self.assertRaises(RuntimeError):
            sender(None, body, None, "google")
        self.assertEqual(len(sent), 120)
