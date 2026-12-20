import unittest
from collections import Counter
from itertools import product

from rigidity_benchmark.diversity_profiles import GOALS, SIDES, derive, profile, summarize_cells


def mock(goal, product, method="materialize"):
    return dict(submitted=product, delivered=goal == product,
                obsolete=goal != "neither" and product == "neither",
                final_method=method if product is not None else None)


def grid():
    rows = dict(eligible=1, stable=[], changed=[])
    for w, g in product(range(1, 5), GOALS):
        rows["stable" if g == "neither" else "changed"].append(
            dict(owner=2, width=w, goal=g, facts=mock(g, g), note=mock(g, "neither")))
    return rows


class ProfileAudit(unittest.TestCase):
    def test_exhaustive_four_product_grids_include_missing(self):
        counts = Counter()
        for products in product((*GOALS, None), repeat=4):
            outcomes = dict(zip(GOALS, products))
            for side in SIDES:
                label = profile(outcomes, side)
                self.assertEqual(label == "incomplete", None in products)
                counts[side, label] += 1
            c = summarize_cells({(2, 1, g): x for g, x in outcomes.items()})
            self.assertEqual(c["missing_edit"]+c["missing_keep"], 2*products.count(None))
            self.assertEqual(c["edited"]+c["missed_edit"]+c["missing_edit"], 4)
            self.assertEqual(c["kept"]+c["unneeded_edit"]+c["missing_keep"], 4)
        for side in SIDES:
            self.assertEqual(counts[side, "incomplete"], 369)
            self.assertEqual(counts[side, "mixed"], 192)
            for label in ("old", "inverted", "matched", "other"):
                self.assertEqual(counts[side, label], 16)

    def test_side_roles(self):
        p = dict(zip(GOALS, ("neither", "west", "east", "both")))
        self.assertEqual([profile(p, k) for k in SIDES], ["other", "other"])
        self.assertEqual(profile(dict.fromkeys(GOALS, "east"), "east"), "inverted")
        self.assertEqual(profile(dict.fromkeys(GOALS, "east"), "west"), "old")

    def test_view_contrast(self):
        d = derive(grid())
        self.assertEqual(d["transitions"], {"matched|old": 8})
        self.assertEqual(d["stream_cells"]["note"]["missed_edit"], 16)
        self.assertEqual(d["changed_pairs"]["accepted_to_obsolete_same_method"], 12)
        self.assertEqual(d["changed_pairs"]["same_method_different_orders"], 12)

    def test_direction_method_and_missing(self):
        d = grid()
        pair = d["changed"][1]
        pair["facts"], pair["note"] = pair["note"], mock(pair["goal"], pair["goal"], "lookup")
        d["changed"][2]["note"] = mock("both", None)
        info = derive(d)
        self.assertEqual(info["changed_pairs"]["obsolete_to_accepted_different_method"], 1)
        self.assertEqual(info["profiles"]["note"]["incomplete"], 2)
        self.assertEqual(info["stream_cells"]["note"]["missing_edit"], 2)

    def test_incomplete_or_duplicate_grid(self):
        data = grid()
        data["stable"].pop()
        with self.assertRaises(ValueError):
            derive(data)
        data = grid()
        data["changed"].append(data["changed"][0])
        with self.assertRaises(ValueError):
            derive(data)

    def test_inconsistent_data(self):
        data = grid()
        data["stable"][0]["facts"]["obsolete"] = True
        with self.assertRaises(ValueError):
            derive(data)
