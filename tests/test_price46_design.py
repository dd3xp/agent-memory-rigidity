from copy import deepcopy
import unittest

from rigidity_benchmark.price46_design import (
    CAP, STUDY, allowed_slots, blocks, build, check_group, design_sensitivity, feasible,
    prior, qualification, task,
)


def sample(coins="01"*24):
    return build(dict(seed="1234"*16, coins=coins))


class HistoryDesign(unittest.TestCase):
    def test_complete_grid_and_slots(self):
        plan = sample()
        self.assertEqual(STUDY, plan["study"])
        self.assertEqual(CAP, len(allowed_slots(plan)))
        self.assertEqual(36, sum(x["phase"] == "acquisition" for x in allowed_slots(plan).values()))
        for g in plan["schedule"]:
            self.assertEqual({(i, c, a) for i in range(1, 5) for c in (True, False)
                              for a in ("a", "b", "off")},
                             {(x["width"], x["changed"], x["arm"]) for x in g["sequence"]})
        for name, match in (("mirrored", True), ("cheap_before", "a")):
            self.assertEqual(3, sum(g[name] == match for g in plan["schedule"]))

    def test_history_coin_independent_of_off_slot_and_visible_order(self):
        a, b = (allowed_slots(sample(t*48)) for t in "01")
        for slot, x in a.items():
            if x["phase"] == "acquisition" or x["arm"] == "off":
                self.assertEqual(x, b[slot])
            else:
                self.assertEqual(dict(x, arm={"a": "b", "b": "a"}[x["arm"]]), b[slot])

    def test_schedule_cannot_be_edited(self):
        with self.assertRaises(ValueError):
            sample("1"*47)
        data = sample()
        data["schedule"][0]["sequence"][0]["width"] += 1
        with self.assertRaises(ValueError):
            allowed_slots(data)

    def test_all_orientations(self):
        self.assertEqual(36864, qualification()["enumerated"])

    def test_every_drawn_orientation(self):
        pool = blocks()
        for g in sample()["schedule"]:
            b = pool[g["owner"]-1]
            check_group(b, g)
            self.assertNotEqual(prior(b, g, "a"), prior(b, g, "b"))

    def test_tariff_does_not_move_with_history(self):
        g = sample()["schedule"][0]
        b = blocks()[g["owner"]-1]
        x, y = [task(b, g, writer=a, old=0) for a in "ab"]
        self.assertNotEqual(x, y)
        self.assertEqual([r["prices"] for r in x["streams"]], [r["prices"] for r in y["streams"]])
        self.assertEqual({22, 34}, {next(iter(feasible(z).values())) for z in (x, y)})
        edited = deepcopy(b)
        edited["perm"] = list(range(7))
        with self.assertRaises(ValueError):
            check_group(edited, g)

    def test_small_sample_warning(self):
        result = design_sensitivity()
        rows = result["iid_sign_sensitivity"]
        self.assertLess(rows[-2]["chance"], .50)
        self.assertGreater(rows[-1]["chance"], .99)
        self.assertEqual(.997156, result["iid_budget_only"][0]["complete"])
