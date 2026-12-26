from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark.price_exchange import audit, build


class ExchangeControl(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.candidate = build()
        cls.result = audit(cls.candidate)

    def test_scope(self):
        self.assertEqual(self.result["model_calls"], 0)
        self.assertEqual(self.result["old_jobs"], 24)
        self.assertEqual(len(self.result["checks"]), 192)
        self.assertEqual(self.result["two_feasible_histories"], 72)

    def test_full_seven_charge_invoices(self):
        for r in self.result["checks"]:
            g = self.candidate[r["block"]-1]
            perm = g["perm"] if r["anchor"] else list(range(7))
            amounts, volumes = [[g[field][i] for i in perm] for field in ("amounts", r["ledger"])]
            offsets = [p*(-1 if r["cheap"] else 1) for p in g["offsets"]]
            valid = {}
            for row in product((0, 1), repeat=7):
                a, v = [sum(x*y for x, y in zip(row, col)) for col in (amounts, volumes)]
                if a == 20 and abs(v-14) <= r["width"]:
                    valid["".join(map(str, row))] = sum(4+p if x else 4-p for x, p in zip(row, offsets))
            self.assertEqual(valid, r["costs"])
            if len(valid) > 1:
                self.assertEqual(max(valid, key=valid.get), r["prior"][1-r["cheap"]])
                self.assertEqual(min(valid, key=valid.get), r["prior"][r["cheap"]])

    def test_breaking_the_correspondence_fails(self):
        for key in ("offsets", "perm", "old", "amounts", "flat"):
            sample = deepcopy(self.candidate)
            sample[0][key] = sample[1][key] if key == "amounts" else []
            with self.subTest(key), self.assertRaises(ValueError):
                audit(sample)
