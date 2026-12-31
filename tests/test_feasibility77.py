from copy import deepcopy
from itertools import permutations, product
import json
import unittest

from research import check_feasibility77 as oracle
from rigidity_benchmark import feasibility77_design as design
from rigidity_benchmark import feasibility77_request as interface
from rigidity_benchmark.structure72_request import MODELS, Request


class DeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = {d: design.make_family(d, design.FIXTURE_SEED, 1) for d in design.FIELDS}

    def test_panel(self):
        for d, example in self.examples.items():
            with self.subTest(domain=d):
                self.assertEqual(example, design.make_family(d, design.FIXTURE_SEED, 1))
                self.assertEqual(len(oracle.price_keys(d, example)), 4)
                values = oracle.audit(d, example)
                self.assertEqual(values["submissions"], (81 if d == "route" else 120) * 6)
                self.assertEqual(values["tests"], 4)
                self.assertEqual(values["old_optimal"], 2)
                self.assertEqual(values["fastest_optimal"], 2)
                self.assertEqual(values["cheapest_without_deadline_fails"], 4)
                self.assertEqual(values["cheap_precedence_violations"], 4 if d == "schedule" else 0)

    def test_malformed(self):
        for d, example in self.examples.items():
            job = example["practice"][0]
            for status in ("completed", "blocked", "output_limit", "invalid_tool"):
                result = interface.execute(d, job, {"order": []}, status)
                self.assertFalse(result["delivered"])
                self.assertIsNone(result["cost"])
                self.assertIsNone(result["totals"])

    def test_deadline_inclusive_and_charges_on_refusal(self):
        for d, example in self.examples.items():
            job = example["practice"][0]
            orders = product(*job["layers"]) if d == "route" else permutations(job["jobs"])
            for order in orders:
                args = {"order": list(order)}
                result = interface.execute(d, job, args, "completed")
                if result["delivered"]:
                    break
            else:
                self.fail("missing practice solution")
            n = result["totals"]["minutes"]
            for limit, allowed in ((n, True), (n - 1, False)):
                receipt = interface.execute(d, dict(job, limit=limit), args, "completed")
                self.assertEqual(receipt["delivered"], allowed)
                self.assertEqual(receipt["cost"], 100)
                self.assertEqual(receipt["charges"], result["charges"])

    def test_reject_design_leaks(self):
        for d, field in design.FIELDS.items():
            for mode in ("fee", "minutes", "duplicate", "label", "order", "deadline"):
                panel = deepcopy(self.examples[d])
                job = panel["tests"][0][0]
                if mode in ("fee", "minutes"):
                    idx = 2 if mode == "fee" else 3
                    job[field][0][idx] += 1
                elif mode == "duplicate":
                    panel["tests"][1] = panel["tests"][0]
                elif mode == "label":
                    job["answer"] = True
                elif mode == "order":
                    job[field].reverse()
                else:
                    job["limit"] += 1
                with self.subTest(domain=d, mode=mode), self.assertRaises(ValueError):
                    oracle.audit(d, panel)

    def test_task_interface(self):
        for d, example in self.examples.items():
            job = example["tests"][0][0]
            content = interface.request_content(d, job)
            self.assertEqual(set(content), {"job", "operation", "rules"})
            self.assertEqual(content["job"], job)
            self.assertIn(", minutes]", content["rules"]["acceptance"])
            for model in MODELS.values():
                r = Request("fixture-no-network", model, content)
                body = json.loads(r.wire_bytes())
                entry = (body["contents"][0]["parts"] if r.kind == "google" else body["input"][0]["content"])
                self.assertEqual(json.loads(entry[0]["text"]), content)

    def test_invalid_input(self):
        for d, seed, i in [("unknown", "test", 1), ("route", "", 1), ("route", "test", True)]:
            with self.assertRaises(ValueError):
                design.make_family(d, seed, i)


if __name__ == "__main__":
    unittest.main()
