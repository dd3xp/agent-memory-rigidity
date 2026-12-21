"""Zero-call checks of the worked-example design and failure counterexamples."""
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import bank_pairing as b
from rigidity_benchmark.bank35_design import plan
from rigidity_benchmark.common34_examples import lookup
from rigidity_benchmark.split_release import CONTRACTS, PAIRS, STREAMS


class BankPairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = Path("research/benchmark-results/release-v34-common-records")
        cls.layout = plan()
        cls.pool = b.records(source)
        cls.groups = cls.layout["schedule"]
        cls.banks = [b.witnesses(cls.pool, r["sources"]) for r in cls.groups]

    def test_first_success_and_last_computation(self):
        self.assertEqual([self.banks[0][i].slot for i in range(4)],
                         ["formal-0001", "formal-0004", "formal-0007", "formal-0011"])
        fourth = self.banks[0][3]
        self.assertEqual(len(fourth.actions), 14)
        self.assertNotEqual(fourth.actions[2], fourth.actions[-2])
        self.assertEqual(b.footprint(fourth)["final_action"][1:], list(PAIRS[3]))

    def test_reject_missing_and_repeated_author(self):
        for ids in [(1, 1, 3, 4), (1, 2, 3, 6), (1, 2, 3, 17)]:
            with self.assertRaises(ValueError):
                b.witnesses(self.pool, ids)

    def test_reject_wrong_catalog_view(self):
        wrong = replace(self.banks[0][0], views=self.banks[0][1].views)
        with self.assertRaises(ValueError):
            b.footprint(wrong)

    def test_no_site_leak(self):
        self.assertEqual([b.direct_support(self.pool, h)["equal_site_multiset"]
                          for h in self.groups], [3, 0, 0, 4])
        for bank in self.banks:
            for item in bank.values():
                projection = b.footprint(item)
                self.assertEqual(set(projection), {"current_view_contract", "final_action", "outcome"})
                self.assertNotIn(b"read ", canonical(projection))
                self.assertNotIn(b"formal-", canonical(projection))

    def test_banks_equal_except_for_pairing(self):
        one = b.exposed(self.banks[0])
        self.assertEqual(len({k for row in one for k in row["banks"]}), 4)
        self.assertEqual({s["bytes_each"] for s in one}, {339})
        for bank in self.banks:
            self.assertEqual(b.exposed(bank), one)

    def test_composition_uses_only_display(self):
        bank = self.banks[0]
        for target, order in product(range(4), repeat=2):
            v = {s: CONTRACTS[k] for s, k in zip(STREAMS, PAIRS[target], strict=True)}
            for ids in b.displayed(order):
                items = [bank[k] for k in ids]
                shown = [b.footprint(e) for e in items]
                self.assertEqual(b.compose(shown, v), PAIRS[target])
                self.assertEqual(lookup(items, tuple(v.values()), False) is None, target not in ids)
                with self.assertRaises(ValueError):
                    b.compose(shown[:1] * 2, v)

    def test_mirrored_goal_uses_the_same_display(self):
        for order, target in product(range(4), repeat=2):
            banks = b.displayed(order)
            self.assertEqual(sorted(banks[0]+banks[1]), list(range(4)))
            for direction in (1, 2):
                for pair in banks:
                    self.assertNotEqual(target in pair, (target ^ direction) in pair)
            self.assertEqual(b.positions(order ^ 3, target),
                             tuple(1-p for p in b.positions(order, target)))
        for bad in (-1, True, 4):
            with self.assertRaises(ValueError):
                b.displayed(bad)

    def test_reversal_balances_positions_at_all_widths(self):
        layouts = b.layouts(self.layout)
        self.assertEqual(len(layouts), 4)
        for seq in layouts:
            self.assertEqual(set(seq), set(range(4)))
            counts = Counter()
            for g, x in zip(self.groups, seq, strict=True):
                for n, w in enumerate(sorted({r["width"] for r in g["sequence"]})):
                    for t in g["edge"]:
                        for part, pos in enumerate(b.positions(x ^ (3*n), t)):
                            counts[w, part, pos] += 1
            self.assertEqual(len(counts), 16)
            self.assertEqual(set(counts.values()), {2})

    def test_cannot_preserve_other_goals(self):
        self.assertEqual(b.margin_check()["tables"], 490)
        for target, order in product(range(4), repeat=2):
            matched, = (x for x in b.displayed(order) if target in x)
            split, = (x for x in b.displayed(order) if target not in x)
            self.assertEqual(set(matched), {target, target ^ 3})
            self.assertEqual(set(split), {target ^ 1, target ^ 2})

    def test_unsigned_counts_can_confuse_copying_for_source_dependence(self):
        rows = b.stress()
        for name in ("copy_first", "copy_last"):
            self.assertEqual(rows[name]["own"], 16)
            self.assertEqual(rows[name]["losses"], 32)
        for name in ("compose", "copy_first", "copy_last", "same_miss", "no_product", "failed_control"):
            self.assertEqual(rows[name]["test"]["net"], 0)
        self.assertEqual(rows["follow_source"]["test"]["net"], 32)
        self.assertEqual(rows["opposite_source"]["test"]["net"], -32)
        self.assertEqual(rows["follow_source"]["test"]["two_sided_p"], 2/65536)

    def test_wrong_side_and_no_product(self):
        for t in range(4):
            self.assertEqual(b.signature(t, t, t ^ 2, None), 1)
            self.assertEqual(b.signature(t, t, None, t ^ 2), -1)
            self.assertEqual(b.signature(t, None, t ^ 2, t ^ 1), 0)
        for bad in (True, -1, 4):
            with self.assertRaises(ValueError):
                b.signature(0, bad, 1, 2)


if __name__ == "__main__":
    unittest.main()
