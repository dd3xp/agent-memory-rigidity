"""Sharp sets for incomplete logs and per-author opportunities."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.facts33_check import synthetic_source
from rigidity_benchmark.facts33_design import plan
from rigidity_benchmark.facts33_identity import bounds, crossing, interval, possibilities
from rigidity_benchmark.facts33_score import summarize
from rigidity_benchmark.facts33_trial import execute

from tests.test_facts33_public import fixture


class MissingOrder(TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        base = Path(temp.name)
        roster = plan()
        result, _ = execute(base/"suite", roster, synthetic_source(base/"source"), fixture, workers=4)
        cls.rows = result["rows"]
        cls.pairs = summarize(roster, result)["pairs"]

    def test_insufficient_summaries_even_with_work_and_goal(self):
        r = bounds(self.rows, self.pairs)
        self.assertEqual(r["observed_excess_j"], 32)
        self.assertEqual(r["feasible_excess_j"], [0, 32])
        self.assertEqual(r["feasible_lost_to_j"], [0, 32])
        self.assertEqual(r["feasible_rescued_from_j"], [0, 0])
        self.assertEqual(len(r["ambiguous"]), 32)

    def test_two_own_baselines_can_give_two_opportunities_per_file(self):
        cross = crossing(self.pairs)
        for key in ("opportunity", "dual", "specific", "added_fixed"):
            self.assertEqual(cross["all"][key], 32)
        self.assertEqual(cross["patterns"]["plus"], {"writer": 16})
        self.assertEqual(cross["same"]["specific"], 16)
        self.assertEqual(cross["mixed"]["specific"], 16)
        with self.assertRaises(ValueError):
            crossing(self.pairs[:-1])

    def test_each_published_order_with_and_without_an_edit(self):
        by_id = {r["slot"]: r for r in self.rows}
        for p in self.pairs:
            for label in ("facts", "plus"):
                score = p[label]
                row = by_id[score["slot"]]
                possible = possibilities(row, score)
                if score["delivered"]:
                    self.assertEqual(possible, [p["target"]])
                else:
                    self.assertEqual(set(possible), {p["incumbent"], p["incumbent"] ^ 3})

    def test_original_is_not_a_rebuild(self):
        for kind in ("direct", "absent"):
            self.assertEqual(possibilities(self.rows[0], {"route": kind}), [])

    def test_distinct_ambiguities_and_missingness(self):
        self.assertEqual(interval([([0], [0, 1]), ([0, 1], [0, 1]), ([0], [0])]), [-1, 2])
        with self.assertRaises(ValueError):
            interval([([0], [])])
