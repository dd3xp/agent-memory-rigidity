from itertools import product
import json
from unittest import TestCase

from research.paper.price_visibility import ROOT, attainable, contrasts, derive, prices


class PriceVisibility(TestCase):
    def test_sparse_frontier_against_enumeration(self):
        tasks = [(22, 34), (22, 26, 34), (22, 24, 32, 34)]
        truth = {(sum(t), t.count(34)) for t in product(*tasks)}
        options = attainable(tasks)
        self.assertEqual(set(options), truth)
        for (price, old), example in options.items():
            self.assertEqual((sum(example), example.count(34)), (price, old))
        for gap in (-18, 0, 4, 24):
            ref = sorted({a-b for i, a in truth for j, b in truth if i-j == gap})
            self.assertEqual(contrasts(options, difference=gap), ref)
        with self.assertRaises(ValueError):
            contrasts(options, fixed=(420, 200))

    def test_orientation_is_an_assignment_and_not_an_extra_sample(self):
        registry = ROOT/"identification-controls/price-reversal/control.json"
        data = json.loads(registry.read_bytes())["checks"]
        self.assertEqual(len(prices(data)), 18)
        changed = next(x for x in data if x["width"] == 3 and x["mirrored"]
                       and x["reversed_price"] and x["ledger"] == "growing")
        fees = changed["costs"]
        mid = next(code for code in fees if 22 < fees[code] < 34)
        fees[mid] = 25
        with self.assertRaises(ValueError):
            prices(data)

    def test_sharp_counterexample_has_the_actual_invoice(self):
        data = derive()
        self.assertEqual(data["with_arm_totals"], list(range(9)))
        self.assertEqual(data["with_individual_prices"], [8])
        self.assertEqual(data["with_difference"], list(range(17)))
        self.assertEqual(data["delivery_and_steps"], list(range(-18, 19)))
        for k, hist in data["compatible_workflow_histograms"].items():
            self.assertEqual(hist.get("34", 0), int(k))
            self.assertEqual(sum(hist.values()), 18)
            self.assertEqual(sum(int(f)*n for f, n in hist.items()), 492)
