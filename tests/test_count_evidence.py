"""Reconstruct the public paired evidence without private provider responses."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.count_analysis import derive, records
from rigidity_benchmark.count_disclosure import dry_adapter, prepare, public_report, run


class CountEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name) / "run"
        cls.plan = prepare(root)
        cls.source = public_report(*run(root, dry_adapter, workers=2, scripted=True))

    def test_all_public_pairs_share_reference_and_history(self):
        data = records(self.source, self.plan)
        output, memory, cue = derive(data)
        self.assertEqual((len(memory), len(cue), len(output["cells"])), (64, 64, 16))
        self.assertTrue(all(d["extra_bytes_above_graph"] == 768 for d in data))
        self.assertTrue(all(p["joint_exact"] and p["total_read_bytes"] == 0 for p in memory + cue))
        self.assertEqual(output["primary"]["estimates"]["eight_minus_two"]["mean"], 0)

    def test_receipt_and_history_tampering(self):
        for key in ("historical_facts_sha256", "catalog_packet_sha256", "normalized_request_sha256"):
            with self.subTest(key=key):
                report = deepcopy(self.source)
                report["episodes"][0][key] = "0" * 64
                with self.assertRaises(ValueError):
                    records(report, self.plan)
        report = deepcopy(self.source)
        report["episodes"][-1]["result"]["trace"][1]["read_bytes"] += 1
        with self.assertRaises(ValueError):
            records(report, self.plan)

    def test_incomplete_pairs_are_rejected(self):
        data = records(self.source, self.plan)
        with self.assertRaises(ValueError):
            derive(data[:-1])
        with self.assertRaises(ValueError):
            derive(data[:-1] + [data[0]])
