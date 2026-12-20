from itertools import product
import unittest

from rigidity_benchmark.diversity_design import plan, GOALS
from rigidity_benchmark.diversity_labels import reassign
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS
from tests.test_diversity_profiles import mock


def data(assigned, owners):
    out = dict(eligible=len(owners), changed=[], stable=[])
    for h, width, goal in product(owners, range(1, 5), GOALS):
        item = dict(owner=h, width=width, goal=goal, facts=mock(goal, goal),
                    note=mock(goal, assigned(h, goal)))
        out["stable" if goal == "neither" else "changed"].append(item)
    return out


class LabelPlacebo(unittest.TestCase):
    def test_constant_physical_answer_is_uninformative(self):
        task = plan()
        old = {r["lesson"]["owner"]: tuple(r["lesson"]["orders"]) for r in task["acquisition"]}
        values = data(lambda h, g: edit_mask(old[h], PAIRS[0]), list(old))
        stats = reassign(task, values)
        self.assertEqual(stats["assignments"], 2520)
        self.assertEqual(stats["summary"]["note"]["histogram"], {"24": 2520})
        self.assertEqual(stats["summary"]["facts"]["observed"], 0)

    def test_exact_copy(self):
        scores = data(lambda h, g: "neither", range(1, 9))
        stats = reassign(plan(), scores)["summary"]["note_minus_facts"]
        self.assertEqual(stats["observed"], 96)
        self.assertEqual(stats["average"], 24)
        self.assertEqual(stats["histogram"]["96"], 1)

    def test_conditional_and_missing(self):
        scores = data(lambda h, g: None, [1, 2, 5])
        result = reassign(plan(), scores)
        self.assertEqual(result["assignments"], 3)
        self.assertEqual(result["changed_pairs_per_assignment"], 36)
        self.assertEqual(result["summary"]["note"]["highest"], 0)
        self.assertIsNone(reassign(plan(), data(lambda *a: None, []))["summary"])
