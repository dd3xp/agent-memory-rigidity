from collections import Counter
from itertools import product
import json
from pathlib import Path
import unittest

from rigidity_benchmark import three_pick_geometry as geometry


def independent_panel(limit, changed, many):
    a = [204, 212, 228, 236, -3932]
    b = [556, 568, 584, 600, 608]
    c = [808, 816, 824, 860, -3308]
    groups = []
    for part, block in enumerate((a, b, c)):
        signed = [(0, 4), (1, 8)]
        for sign in (1, -1):
            rate = 8 if (sign == 1) != (many and part == 2) else 6
            signed.extend((sign*x, rate) for x in block)
        groups.append(signed)
    out = {}
    for i, j, k in product(*groups):
        if -limit <= i[0]+j[0]+k[0] <= limit:
            fee = i[1]+j[1]+k[1]
            out[i[0], j[0], k[0]] = 36-fee if changed else fee
    return out


class ThreePickGeometry(unittest.TestCase):
    def test_independent_enumeration(self):
        for cell in geometry.certify()["cells"]:
            v = independent_panel(cell["tolerance"], cell["changed"], cell["many"])
            self.assertEqual(len(v), cell["width"])
            self.assertEqual(Counter(map(str, v.values())), cell["price_counts"])
            self.assertEqual(sum(v.values()), cell["sum_cost"])
            self.assertEqual(v[0, 0, 0] - min(v.values()), cell["old_excess"])

    def test_width_changes_only_distant_choices_after_eight(self):
        for changed, many in product((False, True), repeat=2):
            core = independent_panel(3, changed, many)
            self.assertEqual(set(core), set(product((0, 1), repeat=3)))
            large = independent_panel(92, changed, many)
            self.assertTrue(core.items() <= large.items())
            self.assertTrue(all(all(v not in (0, 1) for v in p) for p in large.keys()-core.keys()))

    def test_identical_geometry_and_means(self):
        for tol, changed in product((0, 3, 16, 36, 92), (True, False)):
            a, b = (independent_panel(tol, changed, many) for many in (False, True))
            self.assertEqual(set(a), set(b))
            self.assertEqual(sum(a.values()), sum(b.values()))
            self.assertEqual(Counter(a.values()) == Counter(b.values()), tol <= 3)
            if changed:
                self.assertEqual(sum(x == min(a.values()) for x in a.values()), 1)
                self.assertEqual(sum(x == min(b.values()) for x in b.values()), {0:1,3:1,16:29,36:57,92:85}[tol])

    def test_neighborhood_from_independent_triples(self):
        for row in geometry.certify()["cells"]:
            legal = independent_panel(row["tolerance"], row["changed"], row["many"])
            graph = row["graph"]
            n = graph["old_component_size"]
            self.assertEqual(n, 1 if row["width"] == 1 else 8)
            parts = graph["additional_components"]
            self.assertEqual(sum(c["nodes"] for c in parts), len(legal)-n)
            edges = sum(sum(i != j for i, j in zip(a, b)) == 1 for a in legal for b in legal)//2
            self.assertEqual(edges, (12 if n == 8 else 0) + sum(c["edges"] for c in parts))

    def test_snapshot_and_flags(self):
        root = Path(__file__).resolve().parents[1]
        dest = root/"research/benchmark-results/identification-controls/three-picks/geometry.json"
        self.assertEqual(json.loads(dest.read_bytes()), geometry.certify())
        for flags in ((1, True), (True, "False")):
            with self.assertRaises(ValueError):
                geometry.table(*flags)
