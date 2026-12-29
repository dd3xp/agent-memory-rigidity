"""Offline checks using constructed squares only."""
import itertools
import json
import unittest

from research.paper import check_cue_neighbours as review
from research.paper import cue_neighbours as cn


def grid(costs):
    return {(p, n, k): (22, costs[n, k], 22)
            for p, n, k in itertools.product(range(2), repeat=3)}


def labels(hit):
    return {(p, t): cn.LOSS if hit and p else cn.LOW
            for p, t in itertools.product(range(2), cn.LABELS)}


class CueNeighboursTest(unittest.TestCase):
    def test_exhaustive_one_price_squares(self):
        # Corners are origin, other flip, name flip, and diagonal.
        for x, y, z, w in itertools.product((22, 34, None), repeat=4):
            g = grid(dict(zip(cn.SQUARE, (x, y, z, w), strict=True)))
            result, _ = cn.summary({1: g}, [0], scope="strict")
            self.assertEqual(result["origins"], (x, y, z, w).count(34))
            trio = (g[0, 0, 0], g[0, 1, 0], g[0, 0, 1])
            expected = None
            if x == 34:
                if y is None or z is None:
                    expected = "incomplete"
                elif y == z:
                    expected = "both" if y == 22 else "neither"
                else:
                    expected = "name_only" if z == 22 else "other_only"
            self.assertEqual(cn.classify(trio, scope="strict"), expected)

    def test_missing_or_changed_controls_never_prove_recovery(self):
        for control in (0, 2):
            for point in range(3):
                for replacement in (None, 34):
                    trio = [cn.LOSS, cn.LOW, cn.LOSS]
                    vertex = list(trio[point])
                    vertex[control] = replacement
                    trio[point] = tuple(vertex)
                    key = "incomplete" if replacement is None else "control_costly"
                    self.assertEqual(cn.classify(trio, scope="strict"), key if point else None)
                    self.assertEqual(cn.classify(trio, scope="procedure"), "name_only")
                    self.assertEqual(cn.classify(trio, scope="same_starts"),
                                     "name_only" if point else None)

    def test_other_rejection_is_never_counted_as_a_win(self):
        for scope in cn.SCOPES:
            self.assertEqual(cn.classify((cn.LOSS, cn.LOW, (22, None, 22)),
                                         scope=scope), "incomplete")
        with self.assertRaises(ValueError):
            cn.classify((cn.LOSS, cn.LOW, cn.LOW), scope="wrong")

    def test_price_is_fixed_and_direction_is_not_assumed(self):
        # Same choices under both prices. Name-only reversals must be counted.
        g = grid({(n, k): 34 if n else 22 for n, k in cn.SQUARE})
        t = cn.summarize({0: g}, {0: g}, {0: labels(True)})
        r = t["v65"]["strict"]
        self.assertEqual(r["pooled"]["cells"]["name_only"], 4)
        self.assertEqual(r["pooled"]["histories"]["name_only"], 1)
        self.assertEqual(r["original"]["aligned"]["name_only"], 2)
        self.assertEqual(r["repriced"]["aligned"]["name_only"], 0)
        self.assertEqual(t["strict_overlap"]["name_only"]["both_labels"], 1)

    def test_overlap_uses_history_identity(self):
        name = grid({(a, b): 34 if a else 22 for a, b in cn.SQUARE})
        other = grid({(a, b): 34 if b else 22 for a, b in cn.SQUARE})
        tags = {1: labels(True), 2: labels(False), 3: labels(True)}
        tags[3][0, "neutral"] = (22, None, 22)
        t = cn.summarize({1: name, 2: name, 3: other},
                         {3: name, 2: name, 1: other}, tags)
        self.assertEqual(t["all_labels"], 1)
        self.assertEqual(t["strict_overlap"]["name_only"],
                         dict(both=1, v65_labels=1, v66_labels=0, both_labels=0))
        self.assertEqual(t["strict_overlap"]["other_only"]["both"], 0)

    def test_no_inferred_cells_or_unknown_bills(self):
        g = grid(dict.fromkeys(cn.SQUARE, 22))
        tags = {1: labels(False)}
        bad = g.copy()
        del bad[1, 1, 1]
        for altered in [bad, {**g, (0, 0, 1): (22, 0, 22)},
                        {**g, (0, 0, 0): (22, 34)}]:
            with self.assertRaises(ValueError):
                cn.summarize({1: g}, {1: altered}, tags)
        with self.assertRaises(ValueError):
            cn.summarize({1: g}, {2: g}, tags)


class PublicTotalsTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((review.HERE / "cue-neighbours.json").read_bytes())

    def test_agrees_with_earlier_public_margins(self):
        review.check(self.data)

    def test_rejects_an_impossible_intersection(self):
        self.data["strict_overlap"]["name_only"]["both_labels"] = 8
        with self.assertRaises(AssertionError):
            review.check(self.data)

    def test_rejects_omitting_a_reverse_direction(self):
        self.data["v66"]["strict"]["pooled"]["cells"]["other_only"] = 0
        with self.assertRaises(AssertionError):
            review.check(self.data)

    def test_rejects_recounting_a_history_in_two_prices(self):
        r = self.data["v66"]["strict"]["pooled"]
        r["histories"]["name_only"] = 7
        with self.assertRaises(AssertionError):
            review.check(self.data)
