import unittest

from rigidity_benchmark.note_reversal_routes import boundary, skeleton


class RouteChecks(unittest.TestCase):
    def setUp(self):
        self.batch = ["read w3/0", "read w3/1",
                      "materialize replay_then_select select_then_replay", "publish"]

    def test_planned_and_submitted_orders_are_separate(self):
        plan = self.batch[:1] + self.batch[2:]
        self.assertEqual(boundary(plan, 2, None, 1), "scheduled_correct")
        self.assertEqual(boundary(plan, 2, None, 2), "scheduled_wrong")
        self.assertEqual(boundary(plan[:1], 1, None, 1), "no_processing_command")
        self.assertEqual(boundary(self.batch, 4, 1, 0), "wrong_product")
        self.assertEqual(boundary(self.batch, 4, 1, 1), "correct_product")
        self.assertEqual(boundary(self.batch[:3]+["reset"], 4, None, 1),
                         "other_unsubmitted_plan")

    def test_impossible_product_or_execution_rejected(self):
        for steps, order in [(2, 1), (4, 3), (5, None), (-1, None)]:
            with self.assertRaises(ValueError):
                boundary(self.batch, steps, order, 0)
        with self.assertRaises(ValueError):
            skeleton(self.batch[:-1])

    def test_equal_work_is_insufficient(self):
        original = skeleton(self.batch)
        prefix, publish = self.batch[:2], self.batch[3:]
        swapped = ["materialize select_then_replay replay_then_select"]
        self.assertEqual(original, skeleton(prefix+swapped+publish))
        self.assertNotEqual(original, skeleton(prefix[::-1]+swapped+publish))
        self.assertNotEqual(original, skeleton([*prefix, "advance select_then_replay replay_then_select",
                                                *publish]))
        self.assertNotEqual(original, skeleton(["reset"]+self.batch))


if __name__ == "__main__":
    unittest.main()
