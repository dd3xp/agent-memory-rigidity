from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.feasibility77_run import DOMAINS, Transport, layout, slot
from research.feasibility77_confirmation import formal_exclusions
from rigidity_benchmark.durable_native import InfrastructurePause


def synthetic():
    order = list(product((0, 1), (0, 1), ("facts", "self")))
    return dict(domain="route", sample=[dict(owner=i+1, sequence=order) for i in range(64)])


class TrialTests(unittest.TestCase):
    def test_freeze_identities(self):
        rows = layout(synthetic())
        self.assertEqual(set(rows), {slot(i) for i in range(1, 705)})
        for i in range(64):
            self.assertEqual(rows[slot(3*i+3)]["phase"], "write")
            test = [rows[slot(193+i*8+n)] for n in range(8)]
            self.assertTrue(all(m["owner"] == i+1 for m in test))
            self.assertEqual(len({(m["clock"], m["price"], m["arm"]) for m in test}), 8)

    def test_retry_counter_reserves_every_first_send(self):
        with TemporaryDirectory() as tmp:
            item = Path(tmp)/"rpc"
            client = Transport(item, synthetic(), {}, {}, sender=None)
            self.assertRaises(ValueError, Transport, item, synthetic(), {}, {}, sender=None)
            for _ in range(65):
                client._wait("google", 0, client.clock())
            self.assertRaises(InfrastructurePause, client._wait, "google", 0, client.clock())
            for _ in range(703):
                client.in_call = False
                client._wait("google", 0, client.clock())
            self.assertEqual((client.started, client.extra), (768, 64))
            client.in_call = False
            self.assertRaises(InfrastructurePause, client._wait, "google", 0, client.clock())
            for status in (400, 401, 403, 404, 408):
                self.assertIsNone(client.retry_after(dict(error="http", status=status), {}, 1))
            self.assertIsNone(client.retry_after(dict(error="incomplete_network_read"), {}, 1))

    def test_formal_holdout_includes_every_calibration_tariff(self):
        self.assertEqual([len(formal_exclusions(d)) for d in DOMAINS], [2110, 1472])
