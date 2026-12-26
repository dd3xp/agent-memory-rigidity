from collections import Counter
from copy import deepcopy
from unittest import TestCase

from research.paper.ledger_audit import contrast
from research.paper.ledger_bundle import inputs
from research.paper.ledger_checks import (KEYS, analyze, candidates, count, disclosure, enumerate_panels,
                                          totals, transition)
from research.paper.ledger_edits import ladder, savings


class IdentificationTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = inputs()
        cls.menus = {k: [ladder(b, False) for b in v["sheets"]] for k, v in cls.data.items()}

    def test_missing_is_not_zero(self):
        menu = {"0000000": 22, "1111000": 34}
        rows = candidates([menu, menu], [1, 0, 0, 0])
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r.count(None) == 1 and totals(r) == (1, 0, 0, 0) for r in rows))

    def test_capped_pair_absence(self):
        menu = {"0000000": 22, "1111000": 34}
        old = dict(a="1111000")
        missing = dict(note=None, off=None)
        tally = Counter()
        self.assertIsNone(contrast(45, old, menu, missing, tally))
        self.assertEqual(dict(tally), {"missing": 1})
        with self.assertRaises(ValueError):
            contrast(44, old, menu, missing, tally)
        with self.assertRaises(ValueError):
            contrast(45, old, menu, dict(missing, off="0000000"), tally)

    def test_equal_prices_different_savings(self):
        base = {"0000000": 22, "1111000": 34}
        options = candidates([base, dict(base, **{"1100100": 28})], [2, 1, 0, 12])
        self.assertEqual({count([r])[KEYS.index("save3")] for r in options}, {0, 6})

    def test_interior_price_is_not_old(self):
        menu = {"0000000": 22, "1111000": 34, "0010110": 28}
        middle = savings(menu, "0010110")
        old = savings(menu, "1111000")
        self.assertEqual(totals([middle, old]), (2, 1, 1, 18))
        self.assertEqual(transition([(middle, old)], 0, 1), (1, 0, 1, 0, 0, 1, 0, 0, 6))

    def test_conditioning_can_remove_feasible_totals(self):
        key = "v45_up"
        result, _ = enumerate_panels(self.menus[key], self.data[key])
        self.assertLess(result["with_transitions"], result["widths"])
        def saved(vectors):
            return {v[KEYS.index("save3")] for v in vectors}
        self.assertIn(58, saved(result["widths"]))
        self.assertEqual(saved(result["with_transitions"]), {46, 66, 72})

    def test_incompatible_cross_width_counts(self):
        key = "v46_same"
        panel = deepcopy(self.data[key])
        panel["transitions"][0][1] = 6
        with self.assertRaises(ValueError):
            enumerate_panels(self.menus[key], panel)

    def test_impossible_prices(self):
        key = "v45_up"
        panel = deepcopy(self.data[key])
        panel["available"][1][-1] += 1
        with self.assertRaises(ValueError):
            enumerate_panels(self.menus[key], panel)

    def test_no_mixing_marginal_extremes(self):
        key = "v46_same"
        opts, _ = enumerate_panels(self.menus[key], self.data[key])
        marginal = opts["with_transitions"]
        wrong = tuple(min(xs) if i != 4 else max(xs)
                      for i, xs in enumerate(zip(*marginal, strict=True)))
        self.assertNotIn(wrong, marginal)
        with self.assertRaises(ValueError):
            analyze({key: self.data[key]}, {key: wrong})

    def test_extra_information_linkage(self):
        risk = disclosure({2: [{12}, {None}, {12, 0}], 8: [{None}, {12}, {0}]})
        self.assertEqual(risk, dict(positions=3, fixed_before=0, possible_sums=2,
                                    fewest_extra=2, most_extra=3))

    def test_full_observable_check(self):
        offered, limits, exposure = analyze(self.data)
        self.assertEqual(len(offered), 12)
        self.assertEqual(len(limits), 8 * len(KEYS))
        self.assertFalse(any(row["on_shortest"] for row in offered))
        self.assertEqual([r["any3"] for r in offered if r["panel"] == "v46_same"], [0, 3, 6])
        self.assertEqual([r["best3"] for r in offered if r["panel"] == "v46_same"], [0, 0, 0])
        self.assertTrue(all(r["fewest_extra"] > 0 for r in exposure if r["possible_sums"] > 1))
