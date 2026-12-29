"""Synthetic order controls against the registered assignment and paired scorer."""

from collections import Counter
from itertools import product
from unittest import TestCase

from research import rollup_scope_balance as balance
from rigidity_benchmark import rollup_scope_pairs as scoring
from rigidity_benchmark.rollup_material_scope import ORDERS, extra_pairs
from rigidity_benchmark.rollup_scope_design import BLOCKS, assignment


def score(choices):
    """Use the same changed-price four decisions as the frozen primary contrast."""
    def decision(old):
        if old is None:
            return scoring.Decision("rejected", 28)
        return scoring.Decision("old", 34) if old else scoring.Decision("other", 22)
    rows = [
        {(arm, tag): decision(f(i, arm, tag))
         for arm, tag in product(("facts", "procedure"), ("record", "method"))}
        for i, f in enumerate(choices)
    ]
    return scoring._interaction(rows, "procedure", True)


class OrderStressTest(TestCase):
    def check_deck(self, orders):
        counts = Counter(orders)
        self.assertEqual(set(counts), set(ORDERS))
        self.assertEqual(sorted(counts.values()), [5]*4 + [6]*2)
        a, b = (k for k, n in counts.items() if n == 6)
        self.assertTrue(all(x != y for x, y in zip(a, b, strict=True)))

    def check_layout(self, focus, facts):
        self.check_deck(focus)
        self.check_deck(facts)
        blocks = []
        for step in range(6):
            for i in range(32):
                p, a = BLOCKS[(i+step) % 6]
                order = (focus if a == "procedure" else facts)[i]
                blocks.append((i+1, p, a, order))
        self.assertEqual(len(list(assignment(blocks))), 576)

    def test_shared_code_effects(self):
        self.assertEqual(balance.ORDERS, ORDERS)
        self.assertEqual(set(balance.EXTRAS), set(extra_pairs()))
        result = balance.envelope(balance.shared_numbers())
        self.assertEqual((result["cases"], result["max_vote_gap"], result["max_abs_total"]),
                         (384, 2, 2))
        self.assertEqual(result["adjusted_floors"], (1, 1, 1))
        self.assertEqual(balance._margins(),
                         {(0, 32, 0), (11, 11, 10), (11, 10, 11), (10, 11, 11)})

    def test_same_number_rule_cancels_even_when_histories_differ(self):
        books = balance.deck(balance.EXTRAS[0])
        def choose(i, arm, tag):
            mask = balance.RULES[i % 8]
            return mask[books[i].index(tag)]
        scored = score([choose]*32)
        self.assertEqual(scored["counts"]["0"], 32)
        self.assertIsNone(scored["adjusted"])

    def test_all_order_tables_and_lower_bounds(self):
        result = balance.envelope(balance.order_votes())
        self.assertEqual((result["cases"], result["max_vote_gap"], result["max_abs_total"]),
                         (24460, 12, 2))
        self.assertEqual(result["adjusted_floors"],
                         tuple(balance.adjusted(22, k) for k in (10, 9, 8)))
        self.assertTrue(result["adjusted_floors"][1] > .05 > result["adjusted_floors"][2])

    def test_two_rejections_can_create_a_direction_but_not_a_robust_one(self):
        focus, facts = zip(*balance.selection_example(), strict=True)
        self.check_layout(focus, facts)
        for missing in range(3):
            def choose(i, arm, tag):
                if i >= 32-missing and arm == "procedure" and tag == "method":
                    return None
                order = (focus if arm == "procedure" else facts)[i]
                return order[0] == tag
            scored = score([choose]*32)
            self.assertEqual(scored["counts"]["1"], 22)
            self.assertEqual(scored["counts"]["-2"], 10-missing)
            self.assertEqual(scored["total"], 2 + 2*missing)
            self.assertEqual(scored["old_count_bounds"], [2, 2+missing])
            self.assertEqual(scored["adjusted"], balance.adjusted(22, 10-missing))
            self.assertEqual(scored["worst_adjusted"], balance.adjusted(22, 10))

    def test_joint_rule_can_pass_despite_every_balance_constraint(self):
        books, focus, facts = zip(*balance.joint_example(), strict=True)
        self.check_deck(books)
        self.check_layout(focus, facts)
        def choose(i, arm, tag):
            order = (focus if arm == "procedure" else facts)[i]
            return books[i].index(tag) == order.index(tag)
        scored = score([choose]*32)
        self.assertEqual(scored["counts"]["2"], 32)
        self.assertEqual(scored["total"], 64)
        self.assertEqual(scored["adjusted"], 4/2**32)
        self.assertEqual(scored["worst_adjusted"], scored["adjusted"])
        self.assertAlmostEqual(float(balance.alignment_probability())*10**45, 4.635898931)
        # For a fixed book, only one order lines up exactly one of the two
        # nominated tags in the required direction.
        for book in ORDERS:
            signs = [int(book.index("method") == o.index("method"))
                     - int(book.index("record") == o.index("record")) for o in ORDERS]
            self.assertEqual((signs.count(-1), signs.count(1)), (1, 1))

    def test_independent_synthetic_order_draws(self):
        actual = balance.coincidence_simulation(2000)
        self.assertEqual(actual, balance.coincidence_simulation(2000))
        self.assertGreater(actual["positive"], 0)
        self.assertGreater(actual["negative"], 0)
        self.assertLess(actual["positive"] + actual["negative"], actual["draws"])

    def test_prospective_design_uses_same_budget_and_protects_the_core(self):
        for extra in balance.EXTRAS:
            layout = list(balance.prospective_layout(extra))
            books, exposure = zip(*layout, strict=True)
            self.check_deck(books)
            self.check_layout(exposure, exposure)
            core = Counter(balance.edges(layout)[:30])
            self.assertEqual(core, Counter({(y, x): n for (x, y), n in core.items()}))
            for tag in balance.LABELS:
                self.assertEqual({balance.coordinate(b, o, tag) for b, o in layout}, set(range(9)))
        self.assertEqual(balance.prospective_bound(),
                         dict(layouts=6, max_abs_total=2, max_unpaired=2))
