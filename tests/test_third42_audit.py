import unittest

from rigidity_benchmark.third42_audit import track, substitutions
from rigidity_benchmark.third_view import BRIDGE, RECIPES, competitors


class Offline(unittest.TestCase):
    def test_offsetting_lapses(self):
        for g in BRIDGE:
            old = competitors(g)
            def position(u, m):
                return track(g, dict(off=g, uniform=old[u], mixed=old[m]))
            same = position("uniform", "uniform")
            own = position("uniform", "mixed")
            rival = position("mixed", "uniform")
            self.assertEqual([s["primary"] for s in (same, own, rival)], [0]*3)
            self.assertEqual([s["alignment"] for s in (same, own, rival)], [0, 2, -2])

    def test_omissions(self):
        result = track(BRIDGE[0], dict(off=None, uniform=None, mixed=BRIDGE[0]))
        self.assertFalse(result["all_submitted"])
        self.assertEqual(result["primary"], 0)

    def test_neighbor_count(self):
        goal = BRIDGE[0]
        graph = {(site, i, p): (p == goal, p) for site in "abcd" for i in range(2) for p in RECIPES}
        for p in RECIPES:
            d = dict(workspace="a", first=1, east=p[0], west=p[1])
            if p == goal:
                with self.assertRaises(ValueError):
                    substitutions(graph, goal, d)
                continue
            item = substitutions(graph, goal, d)
            self.assertEqual(item["deliveries_after_one_field_edit"], int(sum(a == b for a, b in zip(p, goal)) == 1))
            self.assertEqual(item["deliveries_after_route_change"], 0)
