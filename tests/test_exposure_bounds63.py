"""Independent exhaustive checks on invented service choices and posted prices."""

from itertools import combinations, combinations_with_replacement, product
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
METHOD = runpy.run_path(str(ROOT / "research/benchmark-results/release-v63-practice-reversal/exposure_bounds.py"))


class Coverage(unittest.TestCase):
    def test_tariffs(self):
        for first, second in product(METHOD["ACTIONS"], repeat=2):
            def invoice(name, favored):
                congruent, conflict = METHOD["ACTIONS"][name]
                # Absolute invoice floors, ordered by practice match.
                if favored == "review":
                    return (72, 68)[congruent], (72, 76)[conflict]
                return (76, 72)[congruent], (68, 72)[conflict]
            for favored in ("review", "bundle"):
                a, b = invoice(first, favored), invoice(second, favored)
                self.assertEqual(METHOD["change"](first, second), (b[0] - a[0], b[1] - a[1]))

    def test_all_small_panels(self):
        for n in range(1, 5):
            for pairs in combinations_with_replacement(list(product((-4, 0, 4), repeat=2)), n):
                actual = METHOD["extremes"](iter(pairs))
                for k in range(n+1):
                    combos = list(combinations(range(n), k))
                    for field in ("shared", "separate"):
                        selections = zip(combos, combos) if field == "shared" else product(combos, repeat=2)
                        values = [sum(pairs[i][0] for i in x) + sum(pairs[i][1] for i in y)
                                  for x, y in selections]
                        self.assertEqual(actual[k][field], [min(values), max(values)])

    def test_equal_coverage_opposite_signs(self):
        rows = [METHOD["change"]("both_assigned", "both_other")] * 4
        rows += [METHOD["change"]("both_other", "both_assigned")] * 4
        values = METHOD["extremes"](rows)
        self.assertEqual(values[4], dict(k=4, shared=[0, 0], separate=[-32, 32]))
        self.assertEqual(values[8]["separate"], [0, 0])

    def test_aggregate_only(self):
        names = METHOD["ACTIONS"]
        table = {x: {y: 2 if x == y else 0 for y in names} for x in names}
        choices = dict(transitions=table, observed_services=8,
                       arms={a: dict.fromkeys(names, 2) for a in ("facts", "procedure")})
        self.assertEqual(METHOD["bounds"](choices)[4]["shared"], [0, 0])
        for bad in (True, -1, 3, 1.0):
            table["adaptive"]["adaptive"] = bad
            with self.assertRaises(ValueError):
                METHOD["bounds"](choices)
