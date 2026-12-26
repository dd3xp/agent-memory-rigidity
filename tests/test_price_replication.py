from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark.price44_design import blocks
from rigidity_benchmark.price_replication import generate, prior_amounts, validate


class ReplicationPool(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = generate()
        cls.result = validate(cls.bank)

    def test_strict_disjointness(self):
        old = prior_amounts()
        self.assertEqual(len(old), 54)
        amounts = [tuple(sorted(r["amounts"])) for b in self.bank for r in (b, *b["old"])]
        self.assertEqual(len(set(amounts)), 18)
        self.assertFalse(set(amounts) & old)
        self.assertEqual(self.result["model_calls"], 0)
        self.assertEqual(generate(), self.bank)

    def test_prior_permutation_is_also_excluded(self):
        bank = deepcopy(self.bank)
        bank[2]["amounts"] = list(reversed(blocks()[0]["amounts"]))
        with self.assertRaisesRegex(ValueError, "previously reserved"):
            validate(bank)

    def test_every_stated_line_price_and_full_choice_set(self):
        self.assertEqual(len(self.result["checks"]), 192)
        self.assertEqual(sum(c["excess_if_reused"] == 12 for c in self.result["checks"]), 36)
        for cell in self.result["checks"]:
            b = self.bank[cell["block"]-1]
            chosen_one = 0 if cell["mirrored"] else 1
            target = 33 if cell["mirrored"] else 20
            sign = -1 if cell["reversed_price"] else 1
            fees = [4+sign*x for x in b["offsets"]]
            selected = {}
            for bits in product((0, 1), repeat=7):
                amount = sum(x for x, v in zip(b["amounts"], bits) if v)
                volume = sum(x for x, v in zip(b[cell["ledger"]], bits) if v)
                if amount == target and abs(volume-14) <= cell["width"]:
                    price = sum(f if v == chosen_one else 8-f for f, v in zip(fees, bits))
                    selected["".join(map(str, bits))] = price
            self.assertEqual(selected, cell["costs"])
            self.assertEqual(selected[cell["prior"]]-min(selected.values()), cell["excess_if_reused"])

    def test_price_or_schedule_mutation_fails(self):
        for name in ("flat", "offsets", "old"):
            bank = deepcopy(self.bank)
            bank[0][name] = []
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate(bank)
