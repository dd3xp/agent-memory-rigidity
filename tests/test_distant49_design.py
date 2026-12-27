import unittest

from rigidity_benchmark import distant49_design as design


class DistantDesign(unittest.TestCase):
    def setUp(self):
        self.plan = design.build("01"*32)

    def test_all_geometries(self):
        proof = design.qualification(self.plan)
        self.assertEqual((proof["practice"], proof["matched_jobs"], proof["counterfactuals"]),
                         (48, 192, 1536))
        self.assertEqual(proof["widths"], [4, 20, 36, 52])

    def test_all_slots_and_private_pairs(self):
        schedule = design.allowed_slots(self.plan)
        self.assertEqual((len(schedule), design.CAP), (456, 456))
        for allocation in ([0]*192, [1]*192, [1, 0]*96):
            mapping = design.assign(self.plan, allocation)
            self.assertEqual(len(mapping), 384)
            for g in self.plan["schedule"]:
                pairs = [g["sequence"][i:i+2] for i in range(0, 16, 2)]
                self.assertCountEqual([(u["width"], u["changed"]) for u, v in pairs], design.CONDITIONS)
                for u, v in pairs:
                    self.assertEqual(design.job(g, u), design.job(g, v))
                    self.assertEqual(u["scene"], v["scene"])
                    self.assertEqual({mapping[u["slot"]], mapping[v["slot"]]}, {"procedure", "facts"})
                    self.assertFalse("arm" in u or "arm" in v)

    def test_bad_inputs(self):
        for a in ([False]*192, [0]*191, [2]*192):
            with self.assertRaises(ValueError):
                design.assign(self.plan, a)
        self.plan["schedule"][0]["old"][0]["center"] += 1
        with self.assertRaises(ValueError):
            design.allowed_slots(self.plan)
        with self.assertRaises(ValueError):
            design.build("bad")

    def test_two_sided_boundary(self):
        self.assertEqual(design.directional_power(5, 1, 1), 0)
        self.assertEqual(design.directional_power(6, 1, .5), 1/64)
        self.assertEqual(design.directional_power(12, 0, 1), 0)
