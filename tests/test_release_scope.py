"""Compare retrospective adjustments with full closed testing of every intersection."""

from collections import Counter
from contextlib import redirect_stdout
from fractions import Fraction
import io
from itertools import combinations
import unittest

from research.paper import display_sensitivity as panel
from research.paper import release_inventory as scope


def closure(p):
    """Brute-force intersection tests. Does not use the step-down formula."""
    out = [0] * len(p)
    for k in range(1, len(p)+1):
        for ids in combinations(range(len(p)), k):
            worst = min(1, k*min(p[i] for i in ids))
            for i in ids:
                out[i] = max(out[i], worst)
    return out


class ScopeTest(unittest.TestCase):
    def setUp(self):
        self.raw = scope.rows(scope.ENDPOINTS)

    def test_portable_inventory(self):
        self.assertEqual(scope.check(), 51)
        entries = list(scope.inventory())
        self.assertEqual(sum(bool(x["indexed_rows"]) for x in entries), 13)
        self.assertEqual(sum(x["indexed_rows"] for x in entries), 14)
        self.assertEqual(sum(x["indexed_tests"] for x in entries), 12)
        self.assertEqual(Counter(x["schedule_link"] for x in entries),
                         {"result_bytes": 17, "protocol_bytes": 31,
                          "protocol_canonical": 1, "no_separate_plan": 2})

    def test_v2_six_directories(self):
        two = [x for x in scope.inventory() if x["version"] == 2]
        self.assertEqual(len(two), 6)
        self.assertEqual([x["release"] for x in two if x["indexed_rows"]], [scope.FOLLOWUP.name])
        self.assertFalse(any(x["indexed_tests"] for x in two))

    def test_publication_markers(self):
        log = {"a": [1], "b": [2], "c": [3], scope.ENDPOINTS: [4]}
        self.assertEqual(scope.phase(log, "a", "b", "c"), "earlier")
        self.assertEqual(scope.phase(log, "a", "c", "c"), "same_commit")
        self.assertEqual(scope.phase(log, None, None, "c"), "no_separate_plan")
        for changed in ({"b": [1, 2]}, {"a": []}, {"b": [4]}, {scope.ENDPOINTS: [3]}):
            with self.assertRaises(ValueError):
                scope.phase(log | changed, "a", "b", "c")

    def test_amendment_timing(self):
        v5 = scope.PROTOCOLS / scope.EARLY[5]
        log = {v5: [1], "b": [1], scope.AMENDMENT: [2], "c": [3], scope.ENDPOINTS: [4]}
        self.assertEqual(scope.phase(log, v5, "b", "c"), "earlier")
        for events in ([1], [3], [4], []):
            with self.assertRaises(ValueError):
                scope.phase(log | {scope.AMENDMENT: events}, v5, "b", "c")

    def test_public_tables(self):
        with redirect_stdout(io.StringIO()):
            panel.check()

    def test_intersection_enumeration(self):
        vals = [Fraction(x["two_sided"]) for x in self.raw if x["two_sided"]]
        self.assertEqual(len(vals), 12)
        self.assertEqual([h for _, h, _ in panel.adjusted(vals)], closure(vals))

    def test_exact_bounds(self):
        points = list(panel.sensitivity(self.raw))
        tested = [r for r in points if r["original"]]
        for row in tested:
            p, m = Fraction(row["original"]), row["largest_m_at_five_percent"]
            self.assertLessEqual(m*p, Fraction(1, 20))
            self.assertGreater((m+1)*p, Fraction(1, 20))
            self.assertEqual(row["bonferroni"], min(1, 12*p))
        for col in ("holm", "bonferroni"):
            self.assertEqual([(r["version"], r["status"]) for r in tested
                              if r[col] <= Fraction(1, 20)],
                             [(str(v), "registered") for v in (28, 35, 40, 41)])

    def test_ties_and_inclusion(self):
        values = [Fraction(1, 40)]*2 + [Fraction(1, 1000)]
        result = panel.adjusted(values)
        self.assertEqual(result[0], result[1])
        self.assertEqual(result[1][1], Fraction(1, 20))
        self.assertEqual(result[1][2], 2)
        self.assertEqual(result[::-1], panel.adjusted(values[::-1]))

    def test_unobserved_is_not_a_null(self):
        skip = [x for x in panel.sensitivity(self.raw) if not x["original"]]
        self.assertEqual([x["version"] for x in skip], ["2", "45"])
        for key in ("bonferroni", "holm", "largest_m_at_five_percent"):
            self.assertEqual([x[key] for x in skip], ["", ""])

    def test_pre_assignment_vs_censoring(self):
        eligible = next(x for x in self.raw if x["version"] == "10")
        self.assertEqual(list(panel.sensitivity([eligible]))[0]["original"], "1")
        for wrong in ({"included_units": "27"}, {"version": "45"}, {"two_sided": ""},
                      {"status": "stopped"}, {"assignment_unit": "all"}):
            with self.assertRaises(ValueError):
                list(panel.sensitivity([eligible | wrong]))

    def test_duplicated_contrast(self):
        with self.assertRaises(ValueError):
            list(panel.sensitivity(self.raw + [self.raw[0]]))

    def test_no_input_coercion(self):
        for values in ([], [Fraction(0)], [Fraction(2)], [0.02], [Fraction(-1, 12)]):
            with self.assertRaises(ValueError):
                panel.adjusted(values)
