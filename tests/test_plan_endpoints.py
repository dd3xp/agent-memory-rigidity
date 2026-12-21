import unittest
from itertools import product

from rigidity_benchmark.plan_endpoints import (
    boundary, complete, endpoints, possible_nets, summarize, terminal_pair,
)
from rigidity_benchmark.rebuild_state import EmptyGraph, LEFT
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.common34_design import VIEWS


class PlanEndpointsTest(unittest.TestCase):
    def setUp(self):
        self.pair = "materialize " + " ".join(PAIRS[2])
        self.graph = EmptyGraph({"w1": ("materialize", 5888, "old")}, PAIRS[0], "east")
        self.addCleanup(self.graph.distance.cache_clear)

    def row(self, cmds, arm=VIEWS[0]):
        out = self.graph.evaluate("execute" if cmds else "invalid", cmds)
        return endpoints(self.graph, dict(arm=arm, target=2, commands=cmds, width=1,
                                          slot="fixture", outcome=out))

    def test_tail_preserves_unexecuted_code_and_drops_discarded_candidate(self):
        self.assertEqual(terminal_pair([self.pair, "publish"]), 2)
        self.assertIsNone(terminal_pair([self.pair, "reset", "publish"]))
        self.assertIsNone(terminal_pair(None))
        self.assertIsNone(terminal_pair(["read w1/1"]))
        self.assertEqual(terminal_pair([self.pair]), 2)

    def test_wrong_and_correct_product_stay_fixed(self):
        self.assertEqual(complete(self.graph), [False, False, True, False])
        for k, args in enumerate(PAIRS):
            row = self.row(["read w1/1", "read w1/0", "materialize " + " ".join(args), "publish"])
            self.assertEqual(row["actual"], "delivered" if k == 2 else "wrong")
            self.assertIsNone(row["boundary"])

    def test_insert_only_one_read(self):
        for shard in range(2):
            cmd = [f"read w1/{shard}", self.pair, "publish"]
            row = self.row(cmd)
            self.assertEqual(row["actual"], "absent")
            self.assertEqual(row["boundary"]["inserted_read"], "delivered")
            self.assertEqual(row["boundary"]["remaining_actions"], LEFT - 1)
            self.assertEqual(row["boundary"]["min_suffix_actions"], 3)
            cmd[1] = "materialize " + " ".join(PAIRS[0])
            self.assertEqual(self.row(cmd)["boundary"]["inserted_read"], "wrong")
            cmd[1] = self.pair.replace("materialize", "advance")
            self.assertIsNone(self.row(cmd)["boundary"]["inserted_read"])

    def test_read_only_and_ended_after_processing(self):
        cmds = ["read w1/1", "read w1/0"]
        a = self.row(cmds)
        self.assertEqual(a["boundary"]["min_suffix_actions"], 2)
        self.assertEqual(a["boundary"]["min_suffix_work"], 512)
        self.assertIsNone(a["scheduled_correct"])
        b = self.row(cmds + [self.pair])
        self.assertTrue(b["scheduled_correct"])
        self.assertEqual(b["actual"], "absent")
        self.assertEqual(b["boundary"]["min_suffix_actions"], 1)
        self.assertEqual(b["boundary"]["min_suffix_work"], 0)

    def test_rejection_is_measured_immediately_before_bad_command(self):
        row = self.row(["read w1/0", "read w2/1", self.pair, "publish"])
        self.assertEqual(row["boundary"]["legal_prefix"], 1)
        self.assertEqual(row["boundary"]["min_suffix_work"], 6400)
        self.assertIsNone(row["boundary"]["inserted_read"])
        self.assertEqual(self.row(None)["boundary"], None)

    def test_cannot_buy_more_actions(self):
        cmd = ["read w1/0"] * (LEFT - 2) + [self.pair, "publish"]
        trace = self.row(cmd)["boundary"]
        self.assertIsNone(trace["min_suffix_actions"])
        self.assertIsNone(trace["inserted_read"])
        self.assertIsNone(trace["min_suffix_work"])
        with self.assertRaises(ValueError):
            boundary(self.graph, ["read w1/1", "read w1/0", self.pair, "publish"])

    def test_shared_control_makes_some_nets_impossible(self):
        batch = ["read w1/0", "read w1/1", self.pair, "publish"]
        rows = [self.row(["read w1/0"] if i == 0 else batch, arm) for i, arm in enumerate(VIEWS)]
        x = summarize(rows)["old_minus_no_note"]
        self.assertEqual(x["free_missing_nets"], [0, 2])
        self.assertEqual(x["keep_terminal_pair_nets"], [0, 2])
        with self.assertRaises(ValueError):
            summarize(rows[1:])

    def test_sensitivity_sets_against_individual_enumeration(self):
        for n, m in product(range(4), repeat=2):
            def bucket(k):
                return dict(actual=dict(delivered=1, absent=k), complete_range=[1, 1+k])
            exact = sorted({sum(x[n:]) - 2*sum(x[:n]) - 1 for x in product((0, 1), repeat=n+m)})
            for keep in (True, False):
                self.assertEqual(possible_nets(bucket(n), bucket(m), keep), exact)

    def test_contradictory_replay_rejected(self):
        with self.assertRaises(ValueError):
            endpoints(self.graph, {"commands": ["publish"], "outcome": dict(terminal="invalid")})
