"""A complete finite projection for one eligible history, including an invalid file operand."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical, digest
from rigidity_benchmark.runner import load, save
from rigidity_benchmark.selective_design import plan
from rigidity_benchmark.selective_trial import execute
from rigidity_benchmark.selective_public import derive, project, restore
from rigidity_benchmark.split_learning_control import fixture
from tests.test_selective import scripted, synthetic


class TestSelectiveProjection(unittest.TestCase):
    def test_projection_reproduces_and_rejects_text_or_duplicate_costs(self):
        design = plan()

        def answer(req):
            if 5 < int(req.slot.split("-")[1]) <= 40:
                return fixture(("wrong", "wrong", "record"))(req)
            if req.content.get("prepublication_check") == "verified":
                return synthetic(req, ["read private-operand", "publish"])
            return scripted(req)

        with TemporaryDirectory() as td:
            root = Path(td)
            report, calls = execute(root/"private", design, answer, workers=3)
            for c in calls:
                c["physical_attempts"] = [dict(status=c["status"], receipt_sha256=digest(canonical(c["slot"])),
                    usage=dict(input_tokens=50, output_tokens=21, reasoning_tokens=18))]
            calls[0]["physical_attempts"].insert(0, dict(status="http_429", receipt_sha256="f"*64,
                usage=dict(input_tokens=None, output_tokens=None, reasoning_tokens=None)))
            data, ledger = project(design, report, calls)
            self.assertNotIn(b"private-operand", canonical([data, ledger]))
            self.assertNotIn(b"fixture-", canonical([data, ledger]))
            self.assertNotIn(b"workflow", canonical([data, ledger]))
            save(root/"plan.json", design)
            save(root/"model-decisions.json", ledger)
            save(root/"actions.json", data)
            check = derive(root, root/"out")
            self.assertEqual((check["n"], check["gains"]), (7, 7))
            cost = load(root/"out/costs.json")["all"]
            self.assertEqual((cost["decisions"],cost["physical_requests"],cost["unknown"]["input_tokens"]),
                             (90,91,1))
            strata = load(root/"out/strata.json")["contrasts"]
            self.assertEqual(strata["changed"]["n"], 14)
            self.assertEqual(strata["stable"]["n"], 7)
            self.assertEqual(strata["copy_changed"]["n"], strata["width4_support_changed"]["n"])
            self.assertEqual(strata["changed"]["facts"]["work"], 14*12288)
            private = deepcopy(ledger)
            private[0]["response"] = "never public"
            with self.assertRaises(ValueError):
                restore(design, data, private)
            with self.assertRaises(ValueError):
                restore(design, data, ledger+ledger[:1])
