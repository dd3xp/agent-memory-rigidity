"""Public margins, partial identification and synthetic private joins."""
from itertools import combinations, product
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "research/benchmark-results/identification-controls/fact-recovery"
BOUNDS = runpy.run_path(str(HERE / "public_bounds.py"))
PAIRS = runpy.run_path(str(HERE / "paired.py"))
event = PAIRS["event"]
crossed = PAIRS["crossed"]
OLD = dict(old=True, delivered=True, price=34)
NEW = dict(old=False, delivered=True, price=22)
FAILED = dict(old=True, delivered=False, price=42)


def panel():
    def cell(owner, width, changed):
        job = dict(left=[OLD, NEW], right=[NEW, NEW], facts=[NEW if changed else OLD])
        return dict(owner=owner, width=width, changed=changed, sham=False,
                    jobs=[job.copy(), job.copy()])
    return [cell(i, w, c) for i in range(1, 11) for w in (8, 16) for c in (True, False)]


class CheckPublic(unittest.TestCase):
    def test_limits_against_all_subsets(self):
        for values in ([], [0], [1, 3, 1, 1, 0], [3, 3, 0, 1, 2]):
            for full in range(len(values) + 1):
                totals = [sum(a) for a in combinations(values, len(values) - full)]
                actual = BOUNDS["outside"]([values.count(i) for i in range(4)], full)
                self.assertEqual(actual, [min(totals), max(totals)])
        with self.assertRaises(ValueError):
            BOUNDS["outside"]([1, 0, 2, 0], 4)

    def test_same_order_across_widths(self):
        lo, hi = (2, 0, -2, 0), (-2, 1, 2, -2)
        weights = [abs(a + b) for a, b in zip(lo, hi, strict=True)]
        for k in range(len(weights) + 1):
            expected = {sum(s * (a + b) for s, a, b in zip(signs, lo, hi, strict=True))
                        for signs in product((-1, 0, 1), repeat=4) if sum(map(abs, signs)) == k}
            self.assertEqual(BOUNDS["possible_differences"](weights, k), expected)
        with self.assertRaises(ValueError):
            BOUNDS["possible_differences"](weights, -1)

    def test_allowlist(self):
        first, second = BOUNDS["V47"], BOUNDS["V48"]
        data = PAIRS["custodian"]["_coverage"]([dict(correct=c, unparsed=7-c) for c in (7, 4, 0)])
        self.assertEqual((data["complete"], data["slots"]["correct"]), (1, 11))
        snapshots = {k: dict(features=data, rankable=1, private_row="hidden") for k in (first, second)}
        self.assertEqual(BOUNDS["public_margins"](snapshots),
                         {first: dict(authors=3, complete=1),
                          second: dict(authors=3, complete=1, rankable_groups=1)})

    def test_public_projection(self):
        saved = json.loads((HERE / "counts.json").read_bytes())
        self.assertEqual(BOUNDS["project"](saved["observed_margins"]), saved)


class CheckComparisons(unittest.TestCase):
    def test_delivery_and_reverse(self):
        self.assertEqual(event(OLD, NEW)["costly"], 1)
        self.assertEqual(event(NEW, OLD)["reverse"], 1)
        self.assertEqual(event(NEW, OLD)["joint_price_gap"], -12)
        self.assertEqual(event(OLD, OLD)["aligned"], 1)
        self.assertEqual(event(NEW, NEW)["aligned"], 0)
        for x in [event(FAILED, NEW), event(NEW, FAILED), event(FAILED, FAILED)]:
            self.assertEqual(x["opportunities"], 1)
            self.assertFalse(any(x[k] for k in ("joint", "costly", "reverse", "aligned",
                                               "old_delivery", "joint_price_gap")))
        self.assertEqual(PAIRS["sum_counters"]([event(NEW, OLD)] * 2)["joint_price_gap"], -24)

    def test_omit_whole_histories(self):
        rows = {(i, w, c): event(OLD if i == 0 else NEW, NEW if c else OLD)
                for i in range(4) for w in (2, 8, 16) for c in (False, True)}
        result = PAIRS["single_writer"]([7, 7, 6, 0], rows)
        r = result["repriced"]["all"]
        self.assertEqual([r["complete"]["opportunities"], r["remaining"]["opportunities"]], [6, 6])
        self.assertEqual((r["difference"], r["leave_one_history"]), ("1/2", ["0", "1"]))
        self.assertEqual(result["stable"]["all"]["remaining"]["joint_price_gap"], -72)
        self.assertIsNone(PAIRS["single_writer"]([7, 1, 1, 0], rows)["stable"]["all"]["leave_one_history"])
        self.assertEqual(PAIRS["single_writer"]([7] * 4, rows)["status"], "no variation")

    def test_opposite_orders_and_rank_ties(self):
        features = [4, 2, 1, 7] + [0] * 16
        groups = panel()
        result = crossed(features, groups)
        self.assertEqual(result, crossed(features, reversed(groups)))
        r = result["repriced"]["all"]
        self.assertEqual((r["positive"], r["negative"], r["tied"], r["ranked"]), (1, 1, 8, 2))
        self.assertEqual((r["numerator"], r["denominator"]), (0, 80))
        self.assertEqual((r["omit_range"], r["omit_denominator"]), ([-4, 4], 72))
        self.assertEqual(r["all_comparisons"]["costly"], 40)
        self.assertEqual(result["stable"]["all"]["all_comparisons"]["aligned"], 40)
        self.assertEqual(crossed([1] * 20, groups)["status"], "no variation")

    def test_shared_fact_missing_is_one_job(self):
        groups = panel()
        groups[0]["jobs"][0]["facts"] = [FAILED]
        r = crossed([7, 0] * 10, groups)["repriced"]["8"]
        self.assertEqual((r["facts_failed"], r["fact_jobs"]), (1, 20))
        self.assertEqual(r["all_comparisons"]["failed_peer_comparisons"], 4)
        self.assertEqual((r["all_comparisons"]["joint"], r["numerator"]), (76, 19))

    def test_incomplete_or_duplicate_cell_fails_closed(self):
        groups = panel()
        for bad in (groups[1:], groups + groups[:1], [dict(groups[0], sham=True)] + groups[1:]):
            with self.assertRaises(ValueError):
                crossed([7, 0] * 10, bad)
        groups[0]["jobs"][0]["left"] = [NEW]
        with self.assertRaises(ValueError):
            crossed([7, 0] * 10, groups)
