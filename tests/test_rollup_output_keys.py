"""These tests use public job geometry and artificial policies only."""
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import permutations
import unittest

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark import rollup_output_keys as keys
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup43_design import NAMES, display
from rigidity_benchmark.rollup_geometry import PLANS, neighbors


def cycles(a, b):
    mapping = dict(zip(a, b, strict=True))
    counts = Counter()
    for start in a:
        key = mapping[start]
        n = 1
        while key != start:
            key = mapping[key]
            n += 1
        counts[n] += 1
    return counts


def columns(order):
    return {key: tuple(row[key] for row in order["streams"]) for key in order["streams"][0]}


class KeyControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = replica()["schedule"]
        cls.g = cls.groups[0]
        cls.layout = keys.layouts()[0]

    def test_all_balanced_layouts(self):
        self.assertEqual(len(set(keys.layouts())), 108)
        self.assertEqual(len(keys.layouts()), 108)
        for layout in keys.layouts():
            cells = {c: columns(keys.board(self.g, layout, c)) for c in keys.CELLS}
            base = cells[False, False, False]
            for cell, cols in cells.items():
                self.assertEqual(cycles(cols["stream"], cols["publish_key"]), {3: 3, 4: 4})
                for i, target in enumerate(("prices", "stream", "publish_key")):
                    other = tuple(not b if j == i else b for j, b in enumerate(cell))
                    self.assertEqual([k for k in cols if cols[k] != cells[other][k]], [target])
                    if i:
                        self.assertEqual(cycles(cols[target], cells[other][target]), {1: 1, 2: 2, 4: 4})
                self.assertEqual(cols["volume"], base["volume"])
                self.assertEqual(cols["amount"], base["amount"])

    def test_a_literal_three_pair_swap_cannot_balance_cycles(self):
        # A 3-cycle and a 4-cycle give odd parity. Three transpositions
        # change it, so a fixed field assignment cannot satisfy both cells.
        from rigidity_benchmark.rollup_relabel import EXCHANGE
        same = [p for p in permutations(keys.IDENTITY)
                if cycles(keys.IDENTITY, p) == {3: 3, 4: 4}]
        self.assertTrue(same)
        self.assertFalse(any(cycles(EXCHANGE, p) == {3: 3, 4: 4} for p in same))

    def test_both_tool_plans_fixed_and_all_layouts_detect_skipping_translation(self):
        g = dict(self.g, names=NAMES, view=NAMES)
        before = deepcopy(g)
        for layout in keys.layouts():
            legal = set()
            for cell in keys.CELLS:
                order = keys.board(g, layout, cell)
                costs = h.feasible(order)
                self.assertEqual(sorted(costs.values()), [22, 34])
                legal.add(frozenset(keys.translate(order, p, to_keys=True) for p in costs))
            self.assertEqual(len(legal), 1)
            pair, = legal
            self.assertIn(h.A, pair)
            self.assertNotIn(h.B, pair)
            for (price, name, key), policy, raw, row in keys.examples(g, layout):
                self.assertEqual(row["delivered"], policy != "cheap_without_translation" or price == name)
                if row["delivered"]:
                    pick = {"cheap": price, "name": name, "key": key, "cheap_without_translation": key}
                    self.assertEqual(row["cost"], 22 if price == pick[policy] else 34)
                    self.assertEqual(raw == h.A, key == pick[policy])
                else:
                    self.assertEqual(raw, h.B)
                    self.assertGreater(row["cost"], 0)
        self.assertEqual(g, before)

    def test_public_orders_preserve_graph_charges_and_failed_actions(self):
        self.assertEqual(len(self.groups), 32)
        nodes = edges = 0
        for i, g in enumerate(self.groups):
            layout = keys.layouts()[i]
            original = deepcopy(g)
            for cell in keys.CELLS:
                order = keys.board(g, layout, cell)
                job = h.task(g, item=dict(width=2, changed=cell[0]))
                names = columns(order)
                key_of = dict(zip(g["view"], names["publish_key"], strict=True))
                name_of = dict(zip(g["view"], names["stream"], strict=True))
                mapping = {}
                for bits in PLANS:
                    old = execute_plan(job, bits, "submitted")
                    raw = display(bits, "".join(key_of[x] for x in NAMES))
                    new = keys.evaluate(order, raw)
                    mapping[bits] = raw
                    self.assertEqual(keys.translate(order, new["plan"], to_keys=True), raw)
                    self.assertEqual(new["charges"], {name_of[x]: v for x, v in old["charges"].items()})
                    self.assertEqual(new["plan"], display(bits, "".join(name_of[x] for x in NAMES)))
                    for k in ("totals", "cost", "delivered", "status", "operations"):
                        self.assertEqual(new[k], old[k])
                self.assertEqual(set(mapping.values()), set(PLANS))
                nodes += len(mapping)
                for bits in PLANS:
                    self.assertEqual({mapping[x] for x in neighbors(bits)}, set(neighbors(mapping[bits])))
                    edges += sum(x > bits for x in neighbors(bits))
            self.assertEqual(g, original)
        self.assertEqual((nodes, edges), (32768, 114688))

    def test_no_identity_fallback_or_unverified_vectors(self):
        cell = keys.CELLS[0]
        for bad in ((0, False, False), (False, False), (None, True, False)):
            with self.assertRaises(ValueError):
                keys.board(self.g, self.layout, bad)
        with self.assertRaises(ValueError):
            keys.board(self.g, self.layout._replace(keys=keys.IDENTITY), cell)
        fake = tuple(True if x == 1 else x for x in self.layout.keys)
        with self.assertRaises(ValueError):
            keys.board(self.g, self.layout._replace(keys=fake), cell)
        for key in ("names", "view"):
            with self.assertRaises(ValueError):
                keys.board(dict(self.g, **{key: "AAAAAAA"}), self.layout, cell)
        for key in ("stream", "publish_key"):
            order = keys.board(self.g, self.layout, cell)
            order["streams"][0][key] = order["streams"][1][key]
            with self.assertRaises(ValueError):
                keys.evaluate(order, h.A)
        order = keys.board(self.g, self.layout, cell)
        for invalid in (None, "1020000", "101", []):
            with self.assertRaises(ValueError):
                keys.evaluate(order, invalid)

    def test_single_column_changes_raw_output_or_acted_on_rows(self):
        totals = defaultdict(Counter)
        for i, g in enumerate(self.groups):
            roles = defaultdict(dict)
            for cell, policy, raw, outcome in keys.examples(g, keys.layouts()[i]):
                numeric = h.A if outcome["cost"] == (34 if cell[0] else 22) else h.B
                roles[policy][cell] = (raw, numeric) if outcome["delivered"] else None
            for policy, states in roles.items():
                for axis in range(3):
                    counts = totals[policy, axis]
                    for cell in keys.CELLS:
                        if cell[axis]:
                            continue
                        left = states[cell]
                        right = states[cell[:axis] + (True,) + cell[axis+1:]]
                        if left is not None and right is not None:
                            counts["both"] += 1
                            counts["keys"] += left[0] != right[0]
                            counts["roles"] += left[1] != right[1]
        # Counts of comparable pairs, different raw submissions, different role plans.
        expected = {
            "name": [(128, 0, 0), (128, 128, 128), (128, 128, 0)],
            "key": [(128, 0, 0), (128, 0, 0), (128, 0, 128)],
            "cheap": [(128, 128, 128), (128, 0, 0), (128, 128, 0)],
            "cheap_without_translation": [(0, 0, 0), (0, 0, 0), (64, 0, 64)],
        }
        for policy, axes in expected.items():
            for axis, counts in enumerate(axes):
                got = totals[policy, axis]
                self.assertEqual(tuple(got[k] for k in ("both", "keys", "roles")), counts)

    def test_policy_totals_and_where_key_copy_cannot_be_identified(self):
        seen = defaultdict(Counter)
        for i, g in enumerate(self.groups):
            actions = defaultdict(dict)
            for cell, policy, raw, outcome in keys.examples(g, keys.layouts()[i]):
                actions[cell][policy] = raw
                seen[policy]["paid"] += outcome["cost"]
                if outcome["delivered"]:
                    seen[policy]["high" if outcome["cost"] == 34 else "low"] += 1
                else:
                    seen[policy]["rejected"] += 1
                    seen[policy]["sunk"] += outcome["cost"]
            for (p, n, k), row in actions.items():
                self.assertEqual(row["name"] == row["key"], n == k)
                self.assertEqual(row["cheap_without_translation"] == row["key"], p == n)
                self.assertEqual(row["key"], display(h.A, g["names"]))
        self.assertEqual(seen["name"], dict(paid=7168, high=128, low=128))
        self.assertEqual(seen["name"], seen["key"])
        self.assertEqual(seen["cheap"], dict(paid=5632, low=256))
        self.assertEqual(seen["cheap_without_translation"],
                         dict(paid=7168, high=64, low=64, rejected=128, sunk=3584))


if __name__ == "__main__":
    unittest.main()
