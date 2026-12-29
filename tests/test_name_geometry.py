import json
from itertools import permutations
from pathlib import Path
from unittest import TestCase

from research.paper import name_geometry as geo
from rigidity_benchmark import openness47_design as jobs
from rigidity_benchmark.awm64_design import replica


class NameGeometryTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = geo.calculate()
        cls.panels = cls.results["frozen"]

    def test_snapshot(self):
        path = Path(geo.__file__).with_name("name-geometry.json")
        self.assertEqual(self.results, json.loads(path.read_bytes()))

    def test_non_involutive_rename_uses_destination_not_source(self):
        group = replica()["schedule"][0]
        job = jobs.task(group, item=dict(width=16, changed=True))
        names = group["names"]
        p = (2, 3, 1, 4, 0, 6, 5)
        rename = {names[dest]: names[i] for i, dest in enumerate(p)}
        cell = dict(job, streams=[dict(r, stream=rename[r["stream"]]) for r in job["streams"]])
        old = jobs.display(jobs.A, names)
        self.assertEqual(jobs.feasible(job)[old], 34)
        self.assertEqual(jobs.feasible(cell)[old], 22)
        self.assertEqual(geo.move(p, geo.A), geo.B)
        self.assertFalse(geo.separate(p))
        self.assertEqual(geo.swaps(p), 5)
        remapped = "".join(old[jobs.NAMES.index(rename[name])] for name in jobs.NAMES)
        self.assertEqual(remapped, jobs.display(jobs.B, names))
        inverse = {v: k for k, v in rename.items()}
        rekeyed = "".join(old[jobs.NAMES.index(inverse[name])] for name in jobs.NAMES)
        self.assertNotEqual(rekeyed, remapped)
        self.assertEqual(jobs.feasible(cell)[rekeyed], 34)

    def test_disjoint_triples_and_two_solution_count(self):
        self.assertFalse(set(geo.A) & set(geo.B))
        row = self.panels["2"]
        self.assertEqual(row["old_accepted_per_sheet"], 288)
        self.assertEqual(row["preserving_per_sheet"], {"72": 32})
        self.assertEqual(row["preserving_to_B_per_sheet"], {"36": 32})
        self.assertEqual(self.results["to_B_three_pairs"], 6)
        self.assertEqual(row["preserve_all"]["fewest_swaps_to_save"], {"3": 32})
        self.assertEqual(self.panels["1"]["v65_old_bill"], "rejected")
        self.assertEqual(self.panels["1"]["lost_v65"], {"1": 32})

    def test_generate_all_minimum_exchanges_directly(self):
        # Pair up the endpoint vertices without referring to the permutation table.
        exchanges = []
        for order in permutations(geo.B):
            p = list(range(7))
            for a, b in zip(geo.A, order):
                p[a], p[b] = b, a
            exchanges.append(tuple(p))
        self.assertEqual(set(exchanges), {p for p in geo.endpoints() if geo.swaps(p) == 3})
        self.assertTrue(all(geo.separate(p) for p in exchanges))

    def test_slots_lost_in_fixed_v65_profile(self):
        self.assertEqual(self.panels["8"]["lost_v65"], {"0": 8, "2": 10, "4": 11, "6": 3})
        self.assertEqual(self.panels["16"]["lost_v65"], {"0": 22, "2": 2, "4": 8})
        for w, safe in (("8", 18), ("16", 30)):
            data = self.panels[w]
            self.assertEqual(data["least_lost_to_B"], {"0": safe, "2": 32 - safe})
            self.assertEqual(data["old_only"]["lowest_bill"], {"22": 32})
            self.assertEqual(data["old_only"]["fewest_swaps_to_save"], {"1": 32})
        self.assertEqual(self.panels["8"]["preserve_all"]["lowest_bill"], {"22": 18, "30": 14})
        self.assertEqual(self.panels["16"]["preserve_all"]["lowest_bill"], {"22": 30, "34": 2})

    def test_one_invariant_cannot_replace_the_other(self):
        self.assertEqual(self.panels["8"]["signature_check"]["vertices_differ"], 0)
        self.assertEqual(self.panels["8"]["signature_check"]["pairs_differ"], 14)
        self.assertEqual(self.panels["16"]["signature_check"]["vertices_differ"], 2)
        self.assertEqual(self.panels["16"]["signature_check"]["pairs_differ"], 0)

    def test_literal_three_swaps_do_not_guarantee_global_validity(self):
        s = self.results["same_map_across_widths"]
        self.assertEqual((s["fixed_v65"], s["best_fixed"], s["individually_chosen"]), (7, 11, 18))
        self.assertEqual(s["least_combined_loss"], {"0": 18, "2": 12, "4": 2})
        self.assertEqual(self.results["bank"]["same_map_across_widths"]["feasibility"],
                         dict(joint=46, incompatible=8, eight_only=8, sixteen_only=32, neither=24))

    def test_two_amount_preserving_exchanges_cover_all_jointly_eligible_families(self):
        # Independent check using sets of literal triples and no sheet weights.
        def covers(f, p):
            return all(frozenset(p[i] for i in t) in f for t in f)

        valid = set()
        for p in permutations(range(7)):
            if geo.move(p, geo.A) == geo.B and geo.move(p, geo.B) == geo.A and p[5] == 6:
                if geo.separate(p):
                    valid.add(p)
        self.assertEqual(len(valid), 2)
        _, structures = jobs.bank()
        pairs = {(frozenset(map(frozenset, x)), frozenset(map(frozenset, y)))
                 for _, x, y in structures}
        self.assertEqual(len(pairs), 118)
        self.assertEqual(sum(any(covers(f, p) and covers(g, p) for p in valid)
                             for f, g in pairs), 46)
