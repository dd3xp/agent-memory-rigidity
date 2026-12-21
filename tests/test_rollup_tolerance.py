"""Matched ledgers checked independently of the event executor and search."""
from itertools import product
import unittest

from rigidity_benchmark.rollup_tolerance import BASE, EDIT, control, verify_history, verify_pair


def opposite(bits):
    return bits.translate(str.maketrans("01", "10"))


def winners(amounts, volumes, money, margin):
    results = []
    for bits in product((0, 1), repeat=7):
        a = sum(n*b for n, b in zip(amounts, bits))
        v = sum(n*b for n, b in zip(volumes, bits))
        if a == money and 14-margin <= v <= 14+margin:
            results.append("".join(map(str, bits)))
    return results


class MatchedLedgers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.details = control()
        cls.blocks = cls.details["blocks"]

    def test_inventory_and_scope(self):
        self.assertEqual(self.details["candidate_pairs"], 14)
        self.assertEqual(len(self.blocks), 6)
        self.assertEqual(self.details["plan_evaluations"], 24*128)
        self.assertEqual(self.details["heldout_checks"], 192*128)
        self.assertEqual(self.details["model_calls"], 0)

    def test_distinct_data_and_prices(self):
        unique = set()
        for b in self.blocks:
            rows = [b["ledgers"]] + b["old"]
            for r in rows:
                a = r["amounts"]
                self.assertEqual(len(set(a)), 7)
                unique.add(tuple(sorted(a)))
            for column in zip(*(r["amounts"] for r in rows)):
                self.assertEqual(len(set(column)), 3)
            self.assertEqual(len({tuple(sorted(r["amounts"][:3])) for r in rows}), 3)
        self.assertEqual(len(unique), 18)

    def test_old_task_requires_both_totals(self):
        for b in self.blocks:
            self.assertEqual(len(b["old"]), 2)
            for row in b["old"]:
                for a, plan in ((20, BASE), (33, opposite(BASE))):
                    self.assertEqual(winners(row["amounts"], row["volumes"], a, 4), [plan])
                    self.assertEqual(len(winners(row["amounts"], row["volumes"], a, 14)), 2)

    def test_exact_volume_reassignment(self):
        for b in self.blocks:
            g, f = (b["ledgers"][k] for k in ("growing", "flat"))
            self.assertNotEqual(g, f)
            self.assertEqual(g[3], f[3])
            self.assertEqual(sorted(g[:3]), sorted(f[:3]))
            self.assertEqual(sorted(g[4:]), sorted(f[4:]))
        self.assertEqual(min(sum(a != b for a, b in zip(l["growing"], l["flat"]))
                             for l in (b["ledgers"] for b in self.blocks)), 2)

    def test_every_solution_of_every_cell(self):
        for b in self.blocks:
            ledgers = b["ledgers"]
            keys = set()
            for c in b["cells"]:
                name, goal, t = (c[k] for k in ("ledger", "amount", "tolerance"))
                keys.add((name, goal, t))
                expected = winners(ledgers["amounts"], ledgers[name], goal, t)
                self.assertEqual(c["solutions"], expected)
                self.assertEqual(len(expected), t if name == "growing" else 1)
                self.assertEqual(c["mirrored"], goal in (31, 33))
            self.assertEqual(keys, set(product(("flat", "growing"), (20, 22, 31, 33), range(1, 5))))
            self.assertEqual(len(b["cells"]), len(keys))

    def test_closest_plans_are_identical_in_both_ledgers(self):
        for b in self.blocks:
            for c in b["cells"]:
                anchor = opposite(BASE) if c["mirrored"] else BASE
                closest = EDIT if c["amount"] in (22, 31) else BASE
                if c["mirrored"]:
                    closest = opposite(closest)
                self.assertEqual(c["previous"], anchor)
                self.assertEqual(c["closest"], closest)
                near = [p for p in c["solutions"] if sum(x != y for x, y in zip(p, anchor)) <= 1]
                self.assertEqual(near, [closest])

    def test_flat_menu_cannot_pass_as_growing(self):
        row = self.blocks[0]["ledgers"]
        with self.assertRaisesRegex(ValueError, "Wrong count"):
            verify_pair(dict(row, growing=row["flat"]))

    def test_changed_volume_cannot_pass_with_unchanged_total(self):
        row = self.blocks[0]["ledgers"]
        v = list(row["flat"])
        v[0] -= 1
        v[1] += 1
        with self.assertRaisesRegex(ValueError, "unmatched"):
            verify_pair(dict(row, flat=v))

    def test_old_task_cannot_be_moved_to_the_wrong_plan(self):
        row = self.blocks[0]["old"][0]
        with self.assertRaises(ValueError):
            verify_history(dict(row, amounts=row["amounts"][::-1]))
