import unittest
from dataclasses import replace

from research.paper.acquisition_roles import read
from research.paper.opposed_sources import release
from research.paper.side_inputs import check_triplets, studies
from research.paper.side_pairs import cost_rows, difference, overlap, paired, record_comparison, vote


class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = studies()
        cls.cells = cls.data[35]
        cls.empty = [r for (_, m), r in cls.cells.items() if m == "empty"]

    def test_pairing_integrity(self):
        self.assertEqual([sum(map(len, c.values())) for c in self.data.values()], [128, 192, 128])
        for row in self.cells.values():
            self.assertEqual(len({r.order for r in row.values()}), 4)

    def test_same_answer_cancels(self):
        for x in (None, 0, 1, 2, 3):
            self.assertEqual(vote(1, x) + vote(2, x), 0)

    def test_registered_direction(self):
        for side in (1, 2):
            self.assertEqual(difference(side, side, 0), 1)
            self.assertEqual(difference(side, side ^ 3, 0), -1)
            self.assertEqual(difference(side, 0, side), -1)
            self.assertEqual(difference(side, side, None), 0)
            self.assertEqual(difference(side, side, side ^ 3), 0)

    def test_observed_same_route_discordance(self):
        result = paired(35, "empty", self.empty)
        self.assertEqual((result["joint"], result["different"], result["same_diff"]), (13, 10, 10))
        self.assertEqual((result["own"], result["both_own"], result["rival"]), (13, 1, 0))

    def test_mixed_note_rejected(self):
        changed = [dict(r) for r in self.empty]
        changed[0]["west"] = replace(changed[0]["west"], writer=changed[0]["east"].writer)
        with self.assertRaises(ValueError):
            paired(35, "empty", changed)

    def test_order_uses_preassigned_draw(self):
        plan = read(release(35) / "plan.json")
        check_triplets(plan)
        plan["draws"]["triplets"][0] = (plan["draws"]["triplets"][0] + 1) % 6
        with self.assertRaises(ValueError):
            check_triplets(plan)

    def test_reused_control_not_billed_twice(self):
        bills = list(cost_rows(35, "empty", self.empty))
        self.assertEqual([b["decisions"] for b in bills], [16, 16, 32])
        self.assertEqual(bills[-1]["failed_work"], 195584)

    def test_extremes_and_route_filters(self):
        record, drops = record_comparison(self.cells, "empty")
        self.assertEqual((record["four_equal"], record["strict_recovered"]), (4, 2))
        self.assertEqual([(d["min_net"], d["max_net"]) for d in drops], [(11, 13), (9, 11)])

    def test_three_modes_carry_the_same_scenes(self):
        rows = overlap(self.cells)
        self.assertEqual([r["n"] for r in rows], [11]*3 + [7]*3 + [4]*3)
        self.assertEqual([r["changed"] for r in rows], [9, 5, 0, 6, 2, 0, 3, 1, 0])
