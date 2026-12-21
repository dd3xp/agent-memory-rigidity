import unittest
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.fixed_menu_control import panel
from rigidity_benchmark.split_release import ORDERS, PAIRS, build
from rigidity_benchmark.split_tools import menu
from rigidity_benchmark.strategy_lab import ALGORITHMS, representations
from rigidity_benchmark.third_view import (
    ALL, BRIDGE, RECIPES, competitors, compile_release, execute_release,
    inspect_goal, latest_all, product_hash,
)
from rigidity_benchmark.third_view_control import direction_controls, exact, signed_loss


class ThirdView(unittest.TestCase):
    def test_coverage_at_the_same_side(self):
        counts = Counter()
        for target in BRIDGE:
            for kind, previous in competitors(target).items():
                counts[previous, target.index(ALL)] += 1
                self.assertEqual(sum(x != y for x, y in zip(previous, target)), 1)
                self.assertEqual(previous[0] == previous[1], kind == "uniform")
        self.assertEqual(counts, Counter(product(PAIRS, (0, 1))))
        for x in (*PAIRS, (ALL, ALL)):
            with self.assertRaises(ValueError):
                competitors(x)

    def test_shared_wrong_default_is_not_identified_as_an_effect(self):
        cases = direction_controls()
        for name in ("ignore_history", "repeat_each", "prefer_uniform", "off_failed"):
            self.assertEqual(cases[name]["net"], 0)
            self.assertEqual(cases[name]["two_sided_p"], 1)
        self.assertEqual(cases["only_uniform_sticks"]["net"], 32)
        self.assertEqual(cases["only_mixed_sticks"]["net"], -32)
        t = BRIDGE[0]
        self.assertEqual(signed_loss(t, t, None, t), 1)
        self.assertEqual(signed_loss(t, t, t, None), -1)

    def test_exact_tails(self):
        for k in range(7):
            for i in range(k+1):
                x = [1]*i + [-1]*(k-i) + [0]*2
                tail = sum(abs(sum(z)) >= abs(sum(x)) for z in product((-1, 1), repeat=k))
                self.assertEqual(exact(x)["two_sided_p"], tail/2**k)
        with self.assertRaises(ValueError):
            exact([True, 0])

    def test_all_four_representations_return_the_latest_value(self):
        base = [dict(id="x", value=10, visible=True), dict(id="y", value=40, visible=False)]
        events = [dict(id="x", value=20, visible=True), dict(id="x", value=30, visible=False)]
        views = representations(base, events)
        for op in ALGORITHMS:
            a, b = views[op]
            self.assertEqual(latest_all(op, a | b), [dict(id="x", value=30), dict(id="y", value=40)])
        with self.assertRaises(ValueError):
            latest_all("lookup", {"base": [], "events": []})

    def test_invalid_decision_is_never_filled(self):
        decision = dict(workspace="a", first=1, east=ALL, west=ORDERS[0])
        for variant in (dict(first=True), dict(workspace="b"), dict(east="unknown"), dict(extra=1)):
            with self.assertRaises(ValueError):
                compile_release({"a": "lookup"}, decision | variant)
        del decision["east"]
        with self.assertRaises(ValueError):
            compile_release({"a": "lookup"}, decision)

    def test_publication_uses_the_product_not_the_declared_view(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            ref = build(root/"ref", 12, 34, "distinct", 4, PAIRS[0])
            files = panel(root/"input", ref, ALGORITHMS)
            hashes = {p: product_hash(12, p) for p in RECIPES}
            task = inspect_goal(files, BRIDGE[0], hashes)
            for choice in RECIPES:
                result = execute_release(task, dict(workspace=menu(task)[0]["workspace"], first=1,
                                                   east=choice[0], west=choice[1]))
                self.assertEqual(result.published, choice == BRIDGE[0])
                self.assertEqual(result.observation()["candidate_sha256"], hashes[choice])
            self.assertIsNone(task.candidate)
            self.assertEqual(task.actions_used, 1)
