from unittest import TestCase

from rigidity_benchmark.checklist37_edits import classify, sensitivity
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.split_release import PAIRS


class Exchange(TestCase):
    def setUp(self):
        self.graph = EmptyGraph({"w1": ("materialize", 5888, "old")}, PAIRS[0], "both")
        self.addCleanup(self.graph.distance.cache_clear)
        self.actions = ["read w1/0", "read w1/1", "materialize " + " ".join(PAIRS[3]), "publish"]
        self.legacy = "materialize " + " ".join(PAIRS[0])
        self.win = self.row(self.actions)

    def row(self, cmds):
        obs = self.graph.evaluate("execute" if cmds else "invalid", cmds)
        return dict(slot="fixture", scene=7, commands=cmds, outcome=obs, reference=0, target=3)

    def test_inserted_read_matches_partner(self):
        x = classify(self.graph, self.row(self.actions[1:]), self.win)
        self.assertEqual(x["kind"], "route_only")
        self.assertEqual(x["insertions"]["delivered"], 2)
        self.assertEqual(x["exact_one_read_edits"], [dict(position=0, read="read w1/0")])

    def test_disjoint_failures(self):
        bad = self.actions[:2] + [self.legacy, "publish"]
        x = classify(self.graph, self.row(bad), self.win)
        self.assertEqual(x["kind"], "order_only")
        self.assertTrue(x["same_except_orders"])
        x = classify(self.graph, self.row(bad[1:]), self.win)
        self.assertEqual(x["kind"], "both_needed")
        self.assertEqual(x["insertions"]["wrong"], 2)
        self.assertFalse(x["exact_one_read_edits"])

    def test_no_invented_pair(self):
        for cmds in (None, ["publish"], self.actions[:2], self.actions[:3]+["reset", "publish"]):
            d = classify(self.graph, self.row(cmds), self.win)
            self.assertEqual(d["kind"], "no_final_pair")
            self.assertIsNone(d["route_only_delivers"])
        x = classify(self.graph, self.row(self.actions[:-1]), self.win)
        self.assertEqual(x["kind"], "route_only")
        self.assertFalse(x["insertions"])

    def test_sensitivity_preserves_denominator(self):
        g = dict(arms={"O1": dict(slot="x", delivered=True, submitted=True)})
        slots = sensitivity({"scenes": [g, g]}, {"x"})
        self.assertEqual(slots["O1"], dict(n=2, removed=2, delivered=0, submitted=0))
