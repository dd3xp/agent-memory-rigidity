"""Only synthetic counts and synthetic three-window answers."""

from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_paper_tables import PAIRS, WIDTHS, _frequency, paper_tables
from rigidity_benchmark.awm64_signed_overlap import signed_overlap
from rigidity_benchmark.awm64_window_public import public_summary
from tests.test_awm64_signed_overlap import vary
from tests.test_awm64_window_public import inputs, toy


def aggregate(data):
    summary = public_summary(*inputs(data))
    return summary, signed_overlap(*data, summary)


class Frequency(TestCase):
    def test_every_three_writer_panel(self):
        for bits in product((0, 1), repeat=9):
            rows = [dict(zip(WIDTHS, bits[i:i+3], strict=True)) for i in range(0, 9, 3)]
            single = {w: sum(r[w] for r in rows) for w in WIDTHS}
            pairs = {p: sum(r[p[0]] * r[p[1]] for r in rows) for p in PAIRS}
            counts = [sum(r.values()) for r in rows] + [0] * 29
            self.assertEqual(_frequency(single, pairs, counts.count(3)),
                             [counts.count(k) for k in range(4)])

    def test_same_margins_and_pairwise_counts_but_different_recurrence(self):
        for sets, expected in ((("AB", "AC", "AD"), [28, 3, 0, 1]),
                               (("AB", "AC", "BC"), [29, 0, 3, 0])):
            panels = dict(zip(WIDTHS, map(set, sets), strict=True))
            sizes = {k: len(v) for k, v in panels.items()}
            intersections = {p: len(panels[p[0]] & panels[p[1]]) for p in PAIRS}
            self.assertEqual(sizes, dict.fromkeys(WIDTHS, 2))
            self.assertEqual(intersections, dict.fromkeys(PAIRS, 1))
            self.assertEqual(_frequency(sizes, intersections, len(set.intersection(*panels.values()))),
                             expected)

    def test_reject_impossible_exclusive_regions(self):
        # Nonnegative overall frequency bins would hide a negative singleton at 2.
        with self.assertRaises(ValueError):
            _frequency({"2": 1, "8": 5, "16": 5}, dict(zip(PAIRS, (1, 1, 0))), 0)
        with self.assertRaises(ValueError):
            _frequency(dict.fromkeys(WIDTHS, 12), dict.fromkeys(PAIRS, 0), 0)
        with self.assertRaises(ValueError):
            _frequency(dict.fromkeys(WIDTHS, 5), dict.fromkeys(PAIRS, 0), 1)


class PaperTables(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = aggregate(toy())

    def test_coverage_and_gaps(self):
        doc = paper_tables(*self.source)
        self.assertEqual((doc["observed"], doc["unknown"], doc["four_arm_both_prices"]), (1022, 2, 94))
        for method, obs, four, wide in (("procedure", 95, 95, 31), ("awm_lm", 96, 95, 32),
                                         ("awm_rule", 96, 96, 32)):
            row = doc["methods"][method]
            self.assertEqual(row["bills"]["n"], obs)
            self.assertEqual(row["bills"]["mean_difference"], [12 * obs, obs])
            self.assertEqual(row["wide_complete"], wide)
            self.assertEqual(sum(w["stable_best_delivered"] for w in row["widths"].values()), four)
            self.assertEqual(row["repriced"]["harm"]["observed_width_counts"], [0, 0, 96-obs, obs-64])

    def test_unmatched_harm_is_not_a_common_change(self):
        proc = paper_tables(*self.source)["methods"]["procedure"]
        pair = proc["repriced"]["two_to_sixteen"]
        self.assertEqual(pair["common"], 31)
        h = pair["harm"]
        self.assertEqual([h[k] for k in ("total", "matched_change", "composition")], [1, 0, 1])

    def test_reversals_nondelivery_and_intermediate_cost(self):
        panel = vary({(12, 8, True, "facts"): design.A, (12, 8, True, "procedure"): design.B,
                      (13, 8, True, "procedure"): "miss", (14, 8, True, "facts"): None,
                      (15, 8, True, "facts"): "other", (16, 8, False, "procedure"): design.B})
        proc = paper_tables(*aggregate(panel))["methods"]["procedure"]
        self.assertEqual(proc["repriced"]["both_directions"], 1)
        self.assertEqual(proc["repriced"]["benefit"]["observed_width_counts"], [31, 1, 0, 0])
        self.assertEqual(proc["widths"]["8"]["stable_best_delivered"], 29)
        self.assertEqual(proc["bills"]["joint"], 93)
        self.assertGreater(proc["bills"]["memory_failed_bill"], 0)
        self.assertGreater(proc["bills"]["higher"], proc["repriced"]["harm"]["events"])

    def test_no_joint_delivery(self):
        panel = vary({(i, w, True, "facts"): None for i in range(32) for w in (2, 8, 16)})
        proc = paper_tables(*aggregate(panel))["methods"]["procedure"]
        self.assertIsNone(proc["bills"]["mean_difference"])
        self.assertEqual(proc["repriced"]["eligible_width_counts"], [32, 0, 0, 0])
        self.assertEqual(proc["repriced"]["comparable"], 0)

    def test_reject_changes(self):
        for path in (("excluded", "2", "missing_changed"), ("repriced", "writers", "comparable"),
                     ("repriced", "pairs", "2-16", "harm", "common_change"),
                     ("stable_best", "widths", "8", "benefit"),
                     ("repriced", "pairs", "2-16", "harm_to_benefit"),
                     ("repriced", "bounds", "harm", "repeat", 1)):
            summary, overlap = deepcopy(self.source)
            obj = overlap["methods"]["procedure"]
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] += 1
            with self.assertRaises(ValueError, msg=str(path)):
                paper_tables(summary, overlap)

    def test_round_trip_and_no_forwarding(self):
        summary, overlap = json.loads(json.dumps(self.source))
        expected = paper_tables(summary, overlap)
        overlap["methods"]["procedure"]["repriced"]["pairs"]["2-16"]["debug"] = "sentinel"
        self.assertEqual(expected, paper_tables(summary, overlap))
        summary["debug"] = "sentinel"
        with self.assertRaises(ValueError):
            paper_tables(summary, overlap)
