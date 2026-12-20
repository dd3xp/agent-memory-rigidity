"""Cases in which whole and per-side lookup must disagree or abstain."""
from unittest import TestCase

from rigidity_benchmark.common34_examples import Example, ablate, lookup, rebind


def demonstration(slot, views, args):
    return Example(slot, tuple(views), ("read w4/0", "read w4/1",
                                        "materialize "+" ".join(args), "publish"))


class Coverage(TestCase):
    def setUp(self):
        # Opaque labels and deliberately different dictionaries on the two sides.
        self.all = [demonstration(x+y, x+y, (x.lower(), y.lower()))
                    for x in "AB" for y in "PQ"]
        self.goal = tuple("AQ")
        self.without = [x for x in self.all if x.views != self.goal]

    def test_exact_missing_both_sides_observed(self):
        self.assertIsNone(lookup(self.without, self.goal, False))
        self.assertEqual(lookup(self.without, self.goal, True), ("a", "q"))

    def test_first_missing_either_side(self):
        for example in self.without:
            self.assertIsNone(lookup([example], self.goal, True))
        self.assertIsNone(lookup([], self.goal, True))
        self.assertIsNone(rebind([], None))

    def test_whole_role_count_ignores_repetition(self):
        self.assertEqual(ablate(self.all*2, self.goal), dict(exact=8, parts_only=2, insufficient=6))

    def test_bind_current_fields(self):
        menu = [dict(kind="advance", artifacts=["w6/1", "w6/0"])]
        self.assertEqual(rebind(menu, ("a", "q")), ["read w6/1", "read w6/0", "advance a q", "publish"])

    def test_last_computation_wins(self):
        sample = Example("old", self.goal, ("materialize a p", "materialize a q", "publish"))
        self.assertEqual(lookup([sample], self.goal, False), ("a", "q"))

    def test_no_hint_from_goal_labels(self):
        samples = [demonstration(x.slot, x.views, ("x", "y")) for x in self.without]
        self.assertEqual(lookup(samples, self.goal, True), ("x", "y"))

    def test_only_published_work(self):
        sample = Example("old", self.goal, ("materialize a q", "reset"))
        with self.assertRaises(ValueError):
            lookup([sample], self.goal, False)
