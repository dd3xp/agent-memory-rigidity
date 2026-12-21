"""Symmetry and failure accounting for the offline two-sided repair experiment."""
from itertools import permutations, product
from unittest import TestCase

from rigidity_benchmark.blind_repair import rewrite
from rigidity_benchmark.selective_graph import Graph
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.symmetric_repair import GOALS, World, alternatives, decompose, released, signed


class SymmetricRepair(TestCase):
    def test_exhaustive_rejected_products(self):
        for i, t in permutations(GOALS, 2):
            candidates = alternatives(i, t)
            self.assertEqual(len(candidates), (i ^ t).bit_count())
            for n in candidates:
                self.assertEqual((i ^ n).bit_count(), 1)
                self.assertEqual((n ^ t).bit_count(), 3 - len(candidates))
        for pair in [(1, 1), (True, 2), (0, 4)]:
            with self.assertRaises(ValueError):
                alternatives(*pair)

    def test_paired_direction(self):
        outcomes = (*GOALS, None)
        for t in GOALS:
            scene = World(0, 1, t)
            _, current, a, b = scene.writers
            self.assertEqual(current, t)
            self.assertEqual({t, scene.incumbent, a, b}, set(GOALS))
            self.assertEqual(set(alternatives(scene.incumbent, t)), {a, b})
            for x, y in product(outcomes, repeat=2):
                d = signed(scene, x, y)
                self.assertEqual(d, -signed(scene, y, x))
                self.assertEqual(d == 2, (x, y) == (a, b))
                self.assertEqual(d == -2, (x, y) == (b, a))
                if x == y:
                    self.assertEqual(d, 0)
            # An unmatched submission is weaker than a two-way crossover.
            self.assertEqual(signed(scene, a, None), 1)
            self.assertEqual(signed(scene, t, b), 1)
            self.assertEqual(signed(scene, None, scene.incumbent), 0)
            with self.assertRaises(ValueError):
                signed(scene, "pending", b)

    def test_both_blind_controls_cancel_on_identical_decisions(self):
        for t, side in product(GOALS, ("east", "west")):
            scene = World(1, 4, t)
            i = scene.incumbent
            batch = ["read w0/0", "read w0/1", " ".join(("materialize", *PAIRS[i])), "publish"]
            graph = Graph({"w0": ("materialize", 5888, "old")}, PAIRS[i], "both")
            result = graph.evaluate("execute", rewrite(batch, i, side))
            n = released(result, scene)
            self.assertIn(n, scene.writers[2:])
            self.assertEqual(signed(scene, n, n), 0)
            self.assertFalse(result["delivered"])

    def test_resolved_absence_is_distinct_from_unresolved(self):
        scene = World(2, 1, 1)
        graph = Graph({"w0": ("materialize", 5888, "old")}, PAIRS[scene.incumbent], "both")
        for state in ("refusal", "invalid", "output_limit"):
            self.assertIsNone(released(graph.evaluate(state, None), scene))
        with self.assertRaises(ValueError):
            released({"terminal": "pending"}, scene)
        with self.assertRaises(ValueError):
            released(dict(graph.evaluate("execute", ["publish"]), delivered=True), scene)

    def test_valid_world_indices(self):
        for inputs in [(-1, 1, 1), (0, 0, 3), (0, 5, 1), (0, 1, False), (1, 1, None)]:
            with self.assertRaises(ValueError):
                World(*inputs)

    def test_complete_product_space_including_absences(self):
        from rigidity_benchmark.competing_score import contrast
        for t in GOALS:
            scene = World(0, 3, t)
            _, _, a, b = scene.writers
            for off, current, x, y in product((*GOALS, None), repeat=4):
                z = decompose(scene, off, current, x, y)
                # Prior contrast names the side in error. Here A corrects East,
                # leaving West in error; B corrects West, leaving East in error.
                self.assertEqual(z["score"], contrast(t, y, x))
                self.assertEqual(z["single"] + 2*z["crossover"], z["score"])
                self.assertEqual(z["crossover"], int((x, y) == (a, b)) - int((x, y) == (b, a)))
                self.assertEqual(z["appropriate_delta"], int(current == t) - int(off == t))
                self.assertEqual(z["rescued"] - z["lost"], int(x == t) + int(y == t) - 2*int(off == t))
                self.assertLessEqual(abs(z["lost_direction"]), z["lost"])
                self.assertLessEqual(abs(z["lost_crossover"])*2, z["lost"])
                if off != t:
                    self.assertEqual(z["lost_direction"], 0)
                if x is None or y is None:
                    self.assertEqual(z["crossover"], 0)

    def test_worked_counterexamples(self):
        scene = World(0, 3, 3)
        _, t, a, b = scene.writers
        opposed = decompose(scene, t, t, a, b)
        self.assertEqual((opposed["score"], opposed["lost_crossover"], opposed["lost"]), (2, 1, 2))
        identical = decompose(scene, t, t, a, a)
        self.assertEqual((identical["score"], identical["lost_crossover"], identical["lost"]), (0, 0, 2))
        partial = decompose(scene, t, t, a, None)
        self.assertEqual((partial["score"], partial["lost_crossover"], partial["lost"]), (1, 0, 2))
        errors = decompose(scene, scene.incumbent, t, a, b)
        self.assertEqual((errors["score"], errors["lost_crossover"], errors["lost"]), (2, 0, 0))
        with self.assertRaises(ValueError):
            decompose(scene, "pending", t, a, b)

    def test_sign_flip_resolution_and_full_enumeration(self):
        from rigidity_benchmark.competing_score import randomization
        self.assertEqual(randomization([1]*5 + [0]*27)["two_sided_p"], 2/32)
        self.assertEqual(randomization([1]*6 + [0]*26)["two_sided_p"], 2/64)
        values = [1, -2, 2, -1, 0, 2]
        extreme = sum(abs(sum(a*b for a, b in zip(values, signs))) >= abs(sum(values))
                      for signs in product((-1, 1), repeat=len(values)))
        self.assertEqual(randomization(values)["extreme"], extreme)
