"""Keep cost, eligibility and byte controls independent of the task runner."""
from copy import deepcopy
import unittest

from research.feasibility77_replay import reconstruct
from research.rehearse_feasibility77 import simulate
from rigidity_benchmark import feasibility77_design as design
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark.feasibility77_request import request_content


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = {}
        for domain in design.FIELDS:
            f = design.make_family(domain, design.FIXTURE_SEED, 1)
            episodes, records = simulate(domain, f, 1)
            cls.examples[domain] = f, episodes, records

    def test_permuted_receipts(self):
        for domain, (family, _, records) in self.examples.items():
            history, costs = reconstruct(domain, family, records)
            self.assertEqual(history.keep, (("old", "old"),)*2)
            self.assertEqual(history.switch, (("alternative", "old"),)*2)
            self.assertEqual(costs["self"]["delivered"] - costs["facts"]["delivered"], 24)
            self.assertEqual(history.practice_deliveries, 2)

    def test_no_crossed_or_duplicate_entries(self):
        for domain, (family, _, records) in self.examples.items():
            for mutation in ("duplicate", "wrong job", "missing", "wrong bill", "wrong order", "wrong duration"):
                changed = deepcopy(records)
                tests = changed["tests"]
                result = tests[0]["entry"]
                if mutation == "duplicate":
                    tests[1] = tests[0]
                elif mutation == "wrong job":
                    tests[0]["job"] = tests[2]["job"]
                elif mutation == "missing":
                    tests.pop()
                elif mutation == "wrong bill":
                    result["receipt"]["charges"][0] += 1
                elif mutation == "wrong order":
                    result["args"]["order"].reverse()
                else:
                    result["receipt"]["totals"]["minutes"] += 1
                with self.subTest(domain=domain, change=mutation):
                    self.assertRaises(ValueError, reconstruct, domain, family, changed)

    def test_unknown_does_not_zero_the_bill(self):
        for domain, (family, _, records) in self.examples.items():
            lost = deepcopy(records)
            lost["tests"][0]["entry"] = None
            history, costs = reconstruct(domain, family, lost)
            self.assertEqual(costs["self"]["unknown"], 1)
            self.assertEqual(costs["self"]["delivered"], 300)
            self.assertEqual(sum(p[1] == "unknown" for p in history.keep + history.switch), 1)

    def test_no_note_preserves_both_slots(self):
        for domain, (family, episodes, _) in self.examples.items():
            job = family["tests"][0][0]
            for bad in (None, "", "a " * 161, "b"*2049):
                pair = pairs.paired(domain, job, episodes, bad, dict(facts="a", self="b"))
                self.assertEqual(pair["facts"].wire_bytes(), pair["self"].wire_bytes())
                self.assertNotEqual(pair["facts"].slot, pair["self"].slot)

    def test_memory_is_only_difference(self):
        for domain, (family, episodes, _) in self.examples.items():
            job = family["tests"][0][0]
            expected = request_content(domain, job)
            expected["historical_facts"] = pairs.facts(episodes)
            for x in expected["historical_facts"]:
                self.assertEqual(set(x), {"job", "accepted", "cost", "totals"})
                self.assertEqual(x["cost"], 100)
            for mutation in ("fact", "price", "note"):
                pair = pairs.paired(domain, job, episodes, "x", dict(facts="a", self="b"))
                packet = pair["self"].content
                if mutation == "fact":
                    packet["historical_facts"][0]["accepted"] = False
                elif mutation == "price":
                    packet["job"][design.FIELDS[domain]][0][2] += 1
                else:
                    packet["saved_experience"] = "y"
                self.assertRaises(ValueError, pairs.verify_pair, pair, expected, "x")
