from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rigidity_benchmark.acquisition_control import check
from rigidity_benchmark.acquisition_design import ARMS, BOUNDARY, CLOSED, plan, prepare, qualify
from rigidity_benchmark.acquisition_score import contrast, score
from rigidity_benchmark.split_learning import RULES


PUBLIC = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"
TABLE = PUBLIC / "release-v19-selective" / "learning.json"


class InterfaceDiagnostic(unittest.TestCase):
    def test_siblings_share_state_and_exact_neutral_wire(self):
        layout = plan()
        with TemporaryDirectory() as folder:
            states, requests = prepare(Path(folder), layout)
            for item in layout["schedule"]:
                h, i, arm = item["owner"], item["episode"], item["arm"]
                task, base = states[h, i]
                req = requests[item["slot"]]
                self.assertIsNone(task.candidate)
                self.assertEqual(len(req.content["historical_facts"]), i-1)
                self.assertNotIn("saved_experience", req.content)
                self.assertEqual(req.content["decisions_left"], 1)
                self.assertEqual((req.payload_sha256 == base.payload_sha256), arm == "legacy")
                expected = dict(RULES)
                if arm in ("phase", "both"):
                    expected["catalog"] = CLOSED
                if arm in ("boundary", "both"):
                    expected["final"] += BOUNDARY
                self.assertEqual(req.content, dict(base.content, rules=expected))
                self.assertIsNot(req.content["rules"], base.content["rules"])

    def test_embargoed_rules_are_indistinguishable(self):
        with TemporaryDirectory() as folder:
            result = check(Path(folder), plan(), TABLE.read_bytes())
        self.assertEqual(result["lookup"], dict(skip_catalog=9, inspect_catalog=7))
        self.assertEqual(result["controls"], dict(four_inputs=7, one_input=9, physical_submissions=256,
                                                  worlds=64, catalog_solvable=28))
        self.assertEqual(result["unique_requests"], 64)
        self.assertEqual(result["model_calls"], 0)

    def test_no_relabel_or_truncation(self):
        with TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                qualify(Path(folder), plan(), TABLE.read_bytes() + b" ")
            with patch("rigidity_benchmark.acquisition_design.BOUNDARY", "Different wording"):
                with self.assertRaisesRegex(ValueError, "Unregistered payloads"):
                    prepare(Path(folder)/"drift", plan())
            layout = plan()
            layout["schedule"][0]["inspected"] ^= True
            with self.assertRaises(ValueError):
                prepare(Path(folder), layout)
        with self.assertRaises(ValueError):
            score(plan(), {})

    def test_counterexamples_endpoint_and_direction(self):
        layout = plan()
        for condition in ARMS:
            solved = {r["slot"]: r["arm"] == condition for r in layout["schedule"]}
            result = score(layout, solved)
            self.assertEqual(result["registered"]["supports_improvement"], condition == "both")
            self.assertEqual(result["delivered"][condition], 16)
        self.assertEqual(contrast([0]*16)["two_sided_p"], 1.0)
        self.assertFalse(contrast([1]*5+[0]*11)["supports_improvement"])
        self.assertTrue(contrast([1]*6+[0]*10)["supports_improvement"])
        self.assertFalse(contrast([-1]*6+[0]*10)["supports_improvement"])
        with self.assertRaises(ValueError):
            contrast([1]*15)
        solved["formal-0001"] = 1
        with self.assertRaises(ValueError):
            score(layout, solved)
