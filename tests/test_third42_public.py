"""Offline accountability checks on paired release products and public projections."""
import hashlib
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.runner import load, save
from rigidity_benchmark.third42_design import plan
from rigidity_benchmark.third42_public import aggregate, costs, derive, project, restore
from .test_third42 import synthetic


def receipt(slot, status):
    return dict(status=status, receipt_sha256=hashlib.sha256(slot.encode()).hexdigest(),
                usage=dict(input_tokens=1, output_tokens=2, reasoning_tokens=None))


def fixture(policy, drop=()):
    p = plan()
    report, audit, _ = synthetic(policy, drop)
    for call in audit:
        call["physical_attempts"] = [receipt(call["slot"], call["status"])]
    return (p, *project(p, report, audit))


class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = fixture("uniform")

    def test_derived(self):
        p, public, calls = self.sample
        with TemporaryDirectory() as tmp:
            src = Path(tmp)
            for name, data in (("plan", p), ("actions", public), ("model-decisions", calls)):
                save(src/(name+".json"), data)
            report = derive(src, src/"analysis")
            data = load(src/"analysis"/"strata.json")
            self.assertEqual(report["paths"], 160)
            self.assertEqual(report["primary"]["two_sided_p"], 2/2**32)
            self.assertEqual(data["overall"]["joint"]["101"], 32)
            self.assertEqual(data["overall"]["arms"]["uniform"]["lost_products"], {"assigned": 32})
            self.assertEqual(data["error_site"]["uniform"], {"novel_only": 32})
            self.assertEqual(data["execution"]["changed_off"]["work"], 32*12288)
            self.assertEqual(len(data["crossed"]["tests"]), 32)
            self.assertEqual(data["repeats"], {"off_ok_10": 32})
            self.assertEqual(data["leave_out"]["quartet1"]["net"], 16)
            self.assertEqual(data["familiar"]["0"]["net"], 16)
            self.assertEqual(data["by_width"]["3"]["net"], 8)
            self.assertEqual(data["changed_side"]["east"]["net"], 16)

    def test_no_submissions(self):
        p, public, calls = fixture("absent", (1,))
        rows, stats, _ = restore(p, public, calls)
        data = aggregate(rows, stats, calls)
        self.assertEqual(stats["eligible"], [2])
        self.assertEqual(stats["registered"]["two_sided_p"], 1)
        self.assertEqual(data["missing_bounds"], dict(complete=0, complete_net=0, lower=-16, upper=16))
        self.assertEqual(data["execution"]["changed_mixed"]["work"], 0)
        self.assertEqual(data["execution"]["changed_mixed"]["catalog"], 16*768)
        self.assertEqual(data["overall"]["arms"]["uniform"]["lost_products"], {"absent": 16})

    def test_no_quartet(self):
        p, public, calls = fixture("mixed", (1, 5))
        rows, stats, lessons = restore(p, public, calls)
        self.assertIsNone(stats["registered"])
        self.assertEqual(aggregate(rows, stats, calls)["overall"]["changed"], 0)
        self.assertEqual((len(calls), len(lessons)), (24, 16))

    def test_retry_and_costs(self):
        p, public, calls = deepcopy(self.sample)
        fail = receipt("failure", "http_429")
        fail["usage"] = dict.fromkeys(fail["usage"])
        calls[0]["physical_attempts"].insert(0, fail)
        restore(p, public, calls)
        cost = costs(p, calls)
        self.assertEqual(cost["old"]["decisions"], 16)
        self.assertEqual(cost["write"]["decisions"], 8)
        self.assertEqual(cost["all"]["physical_requests"], 185)
        self.assertEqual(cost["all"]["unknown"]["input_tokens"], 1)
        self.assertEqual(cost["all"]["unknown"]["reasoning_tokens"], 185)
        self.assertEqual(cost["old"]["failed_usage_subset"]["physical_requests"], 1)
        calls[0]["physical_attempts"][:0] = [receipt(f"extra{x}", "http_503") for x in range(16)]
        with self.assertRaises(ValueError):
            restore(p, public, calls)

    def test_tampering(self):
        p, public, calls = deepcopy(self.sample)
        for key, bad in (("slot", "wrong"), ("terminal", "refusal"), ("unlisted", "private")):
            modified = deepcopy(public)
            modified["decisions"][0][key] = bad
            with self.assertRaises(ValueError):
                restore(p, modified, calls)
        with self.assertRaises(ValueError):
            restore(p, public, calls[::-1])
        del public["decisions"][3]
        with self.assertRaises(ValueError):
            restore(p, public, calls)
