"""No model calls. Verify small exact problems and aggregate release contracts."""

import csv
import io
import json
import unittest
from collections import Counter
from fractions import Fraction
from itertools import combinations, product

from research.paper.evidence_units import DATA, alignment_range, exact_tail, tables, verify


def fixture():
    return json.loads((DATA / "block-counts.json").read_bytes())


class Counting(unittest.TestCase):
    def test_sign_changes_keep_size_two_together(self):
        for observed in ([2, 1, 2, -1], [0, 0], [2, -2, 0, -1], [-2, -2, -1]):
            h = [observed.count(i) for i in range(-2, 3)]
            brute = [sum(x * s for x, s in zip(observed, flips))
                     for flips in product([-1, 1], repeat=len(observed))]
            target = abs(sum(observed))
            self.assertEqual(exact_tail(h), Fraction(sum(abs(v) >= target for v in brute), len(brute)))

    def test_ties_do_not_multiply_sample(self):
        self.assertEqual(exact_tail([0, 0, 100, 0, 0]), 1)
        self.assertEqual(exact_tail([0, 0, 100, 3, 0]), Fraction(1, 4))
        self.assertEqual(exact_tail([0, 0, 0, 0, 3]), Fraction(1, 4))

    def test_margins_agree_with_all_subsets(self):
        for n in range(1, 6):
            for a, b in product(range(n + 1), repeat=2):
                support = Counter(sum(i < a for i in subset) for subset in combinations(range(n), b))
                result = alignment_range([(n, a, b, 1)], min(support))
                self.assertEqual(result["max_overlap"], max(support))
                self.assertEqual(result["uniform_mass"], {
                    str(k): str(Fraction(v, sum(support.values()))) for k, v in support.items()})

    def test_unavoidable_overlap_across_strata(self):
        result = alignment_range([(4, 4, 4, 1), (4, 3, 2, 1), (4, 3, 1, 1)], 6)
        self.assertEqual((result["min_overlap"], result["max_overlap"]), (5, 7))
        self.assertEqual(result["uniform_mean"], "25/4")
        self.assertEqual(result["uniform_mass"], {"5": "1/8", "6": "1/2", "7": "3/8"})

    def test_impossible_inputs(self):
        for row in ([], [0, 1], [1, 0, 0, -1, 1], [0, True, 1, 1, 1]):
            with self.assertRaises(ValueError):
                exact_tail(row)
        for margins in ([], [(4, 5, 3, 1)], [(4, 3, 4, 0)], [(4, 3, 4, 1)]):
            with self.assertRaises(ValueError):
                alignment_range(margins, 0)


class Evidence(unittest.TestCase):
    def test_release(self):
        verify(DATA)
        result = json.loads(tables(fixture())["support.json"])
        self.assertEqual((result["history_uses"], result["distinct_histories"]), (70, 62))
        self.assertEqual((result["block_uses"], result["distinct_blocks"]), (37, 35))
        self.assertEqual(result["evaluation_records"], 1343)
        same = result["matched_overlap"]["jointly_eligible"]
        self.assertEqual((same["opportunities"], same["losses_in_both"]), (10, 1))

    def test_delivery_direction_changes(self):
        rows = list(csv.DictReader(io.StringIO(tables(fixture())["delivery.csv"])))
        self.assertEqual([r["gain"] for r in rows], ["4", "-12"])
        self.assertEqual([r["old_losses"] for r in rows], ["2", "12"])

    def test_field_order_never_changes_tables(self):
        data = fixture()
        reordered = json.loads(json.dumps(data), object_pairs_hook=lambda v: dict(reversed(v)))
        self.assertEqual(tables(data), tables(reordered))

    def test_reference_reuse(self):
        rows = list(csv.DictReader(io.StringIO(tables(fixture())["reuse.csv"])))
        for name, expected in (("all_three_edges", (216, 108, 72)),
                               ("high_vs_low_plus_high_vs_off", (144, 108, 72)),
                               ("price_panel_high_vs_off", (72, 72, 36))):
            r = next(t for t in rows if t["projection"] == name)
            self.assertEqual(tuple(int(r[k]) for k in (
                "appearances", "distinct_records", "shared_with_focal_records")), expected)

    def test_stopped_is_not_confirmatory(self):
        data = fixture()
        row = next(t for t in data["studies"] if t["study"] == "interrupted")
        row["analysis"] = "registered"
        row["tail"] = "1/32"
        with self.assertRaisesRegex(ValueError, "missing scenes"):
            tables(data)

    def test_detect_corruption(self):
        for path in (("provenance", "shared_histories"), ("paired", "overlap", "both"),
                     ("paired", "delivery", "bound", "unique_off"),
                     ("paired", "off_success_in_both", "neither"),
                     ("studies", 1, "blocks", "net")):
            data = fixture()
            obj = data
            for name in path[:-1]:
                obj = obj[name]
            obj[path[-1]] += 1
            with self.assertRaises(ValueError):
                tables(data)

    def test_one_block_has_no_leave_one_result(self):
        values = list(csv.DictReader(io.StringIO(tables(fixture())["units.csv"])))
        single = next(r for r in values if r["study"] == "third")
        self.assertEqual((single["min_omit"], single["max_omit"]), ("", ""))
        flat = next(r for r in values if r["study"] == "tolerance")
        self.assertEqual((flat["design_tail"], flat["hypothetical_block_sign_tail"]), ("1", ""))

    def test_reject_duplicate_study(self):
        data = fixture()
        data["studies"][0] = data["studies"][-1]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            tables(data)
