from unittest import TestCase

from research.paper.rebuild import difference, group, read_table, swaps


class PaperEstimates(TestCase):
    def test_independent_swaps_keep_scene_magnitudes(self):
        result = swaps([2, 1, 1, 0], {"net": 4, "two_sided_p": .25})
        self.assertEqual(result["nonzero"], 3)
        self.assertEqual(result["exact_tail"], "1/4")
        with self.assertRaises(ValueError):
            swaps([2, 1, 1, 0], {"net": 4, "two_sided_p": .125})

    def test_cancelling_losses_survive(self):
        pairs = [dict(a=True, b=False), dict(a=False, b=True)]
        cells = difference(pairs, bool, "a", "b")
        self.assertEqual((cells["loss"], cells["rescue"]), (1, 1))
        self.assertEqual(cells["reference"], cells["treatment"])

    def test_scenes_require_distinct_slots_and_arms(self):
        for second in (dict(slot="a", arm="off"), dict(slot="b", arm="note")):
            with self.assertRaises(ValueError):
                group([dict(slot="a", arm="note"), second], lambda x: 1, "arm")

    def test_cost_table_refuses_to_hide_a_missing_pair(self):
        data = {price: {str(k): dict(joint=4, mean=k) for k in (1, 2, 4, 8)}
                for price in ("low_upfront", "original")}
        analysis = {"read_cost": {"joint_changed_bytes": data}}
        self.assertIn("| Reduced first-read price | 1 | 2 | 4 | 8 |", read_table(analysis))
        data["low_upfront"]["2"]["joint"] -= 1
        with self.assertRaises(ValueError):
            read_table(analysis)
