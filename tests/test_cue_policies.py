"""Observable policy tests with synthetic symbols, no release answer keys."""

from dataclasses import replace
from itertools import permutations, product
import unittest

from research.paper.cue_policies import (
    Example, Screen, compatible_products, one_example, predictions, renamed_predictions,
)

V = ("mark", "tint")
A = ("cut", "fill")


def case(want=(0, 1), records=(), names=V, acts=A):
    def labels(bits):
        return tuple(names[i] for i in bits)

    shown = tuple(Example(labels(bits), tuple(acts[i] for i in bits)) for bits in records)
    return Screen(names, acts, labels(want), shown)


class Policies(unittest.TestCase):
    def test_empty_is_not_evidence_for_retrieval(self):
        results = predictions(case())
        self.assertEqual({k for k, v in results.items() if v is not None}, {"same_rank", "reverse_rank"})
        self.assertEqual(results["same_rank"], A)
        self.assertEqual(results["reverse_rank"], A[::-1])

    def test_exact_and_parts_exclude_one_another(self):
        cases = [case(records=[(0, 1)] * 2), case(records=[(1, 1), (0, 0)])]
        whole, parts = map(predictions, cases)
        self.assertEqual(whole["whole"], parts["parts_only"])
        self.assertIsNone(parts["whole"])
        self.assertIsNone(whole["parts_only"])
        self.assertEqual(whole["one_example"], parts["one_example"])

    def test_unrepresented_side_abstains(self):
        p = predictions(case(records=[(0, 0), (1, 0)]))
        self.assertIsNone(p["parts_only"])
        self.assertEqual(p["one_example"], A)

    def test_tied_frequency_uses_display_order(self):
        first = case(records=[(1, 1), (0, 0)])
        self.assertEqual(predictions(first)["frequent"], ("fill", "fill"))
        self.assertEqual(predictions(replace(first, successes=first.successes[::-1]))["frequent"],
                         ("cut", "cut"))
        popular = case(records=[(1, 1), (0, 0), (0, 0), (1, 0)])
        self.assertEqual(predictions(popular)["frequent"], ("cut", "cut"))
        self.assertEqual(predictions(popular)["last"], ("fill", "cut"))

    def test_single_observation_suffices_for_arbitrary_side_bijections(self):
        # Both possible orientations on each side. The target is only used to assert the result.
        for a, b in product(permutations(A), repeat=2):
            for before, now in product(product(range(2), repeat=2), repeat=2):
                old = Example(tuple(V[i] for i in before), (a[before[0]], b[before[1]]))
                screen = Screen(V, A, tuple(V[i] for i in now), (old,))
                answer = a[now[0]], b[now[1]]
                self.assertEqual(one_example(screen), answer)
                self.assertEqual(compatible_products(screen, (0, 1)), {answer})
                for mask, count in [((), 4), ((0,), 2), ((1,), 2)]:
                    feasible = compatible_products(screen, mask)
                    self.assertIn(answer, feasible)
                    self.assertEqual(len(feasible), count)

    def test_other_examples_cannot_change_first_binding(self):
        one = case(records=[(1, 1)])
        # Contradict the first example on purpose.
        more = replace(one, successes=one.successes + (Example(V, A[::-1]),))
        self.assertEqual(one_example(more), one_example(one))
        self.assertNotEqual(predictions(more)["whole"], one_example(more))

    def test_one_example_requires_bijection(self):
        original = case(records=[(0, 0)])
        # A constant function per side is compatible with this observation too.
        self.assertNotEqual(one_example(original), ("cut", "cut"))
        self.assertEqual(original.successes[0].arguments, ("cut", "cut"))

    def test_token_permutation_invariance(self):
        screen = case(records=[(0, 0), (1, 1), (0, 1)])
        expected = predictions(screen)
        cases = list(renamed_predictions(screen))
        self.assertEqual(len(cases), 4)
        for i, j, row in cases:
            for name, value in expected.items():
                if i != j and name in ("same_rank", "reverse_rank"):
                    self.assertNotEqual(row[name], value)
                else:
                    self.assertEqual(row[name], value)

    def test_ordinal_policy_can_be_systematically_wrong(self):
        for target in product(range(2), repeat=2):
            p = predictions(case(target, [(0, 0)], acts=A[::-1]))
            self.assertNotEqual(p["same_rank"], p["one_example"])
            self.assertEqual(p["reverse_rank"], p["one_example"])

    def test_unknown_or_hidden_symbols_rejected(self):
        for field in ({"views": ("mark", "mark")}, {"operands": ("cut",)},
                      {"requested": ("mark", "secret")},
                      {"successes": (Example(V, ("cut", "?")),)}):
            with self.assertRaises(ValueError):
                replace(case(), **field)
        with self.assertRaises(ValueError):
            compatible_products(case(), (0,))
        with self.assertRaises(ValueError):
            compatible_products(case(records=[(0, 0)]), (3,))
