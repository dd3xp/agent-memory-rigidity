import unittest

from rigidity_benchmark import bound_release as br


class RouteInterface(unittest.TestCase):
    def setUp(self):
        self.menu = br.sites(27156890, 4, 1)
        self.site = list(self.menu)[1]
        self.choice = dict(workspace=self.site, first=1, east=br.PAIRS[2][0], west=br.PAIRS[2][1])

    def test_no_default_or_inferred_parameters(self):
        for k in self.choice:
            bad = dict(self.choice)
            del bad[k]
            with self.assertRaises(ValueError):
                br.compile_choice(self.menu, bad)
        for extra in (dict(answer="right"), dict(workspace="missing"), dict(first=True),
                      dict(east="undefined"), dict(west=None), dict(first="0")):
            with self.assertRaises(ValueError):
                br.compile_choice(self.menu, self.choice | extra)

    def test_exposes_all_selected_fields(self):
        self.assertEqual(br.compile_choice(self.menu, self.choice), [
            f"read {self.site}/1", f"read {self.site}/0",
            f"{self.menu[self.site][0]} select_then_replay replay_then_select", "publish"])

    def test_every_width_has_eight_routes_and_all_four_products(self):
        data = br.qualification()
        self.assertEqual((data["distinct_layouts"], data["graph_paths"],
                          data["delivered_paths"], data["directional_outcome_tables"]),
                         (10, 5120, 1280, 500))
        self.assertEqual(data["model_calls"], 0)
        self.assertEqual(data["physical"]["published"], 320)
        self.assertEqual(data["physical"]["rejected"], 960)

    def test_only_delivery_opportunities_count(self):
        for goal in range(4):
            a, b = goal ^ 1, goal ^ 2
            self.assertEqual(br.score(goal, goal, a, b), 2)
            self.assertEqual(br.score(goal, goal, b, a), -2)
            self.assertEqual(br.score(goal, goal, goal, b), 1)
            self.assertEqual(br.score(goal, None, a, b), 0)
            self.assertEqual(br.score(goal, goal, a, a), 0)
            self.assertEqual(br.score(goal, a, a, b), 0)
            self.assertEqual(br.score(goal, goal, None, None), 0)
        with self.assertRaises(ValueError):
            br.score(1, True, 0, 3)


if __name__ == "__main__":
    unittest.main()
