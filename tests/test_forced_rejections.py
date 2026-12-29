"""Check pooled rejection bounds by explicitly enforcing distinct public jobs."""
import json
from pathlib import Path
from unittest import TestCase

from research.paper import forced_rejections as r
from research.paper.exchange_guard import enumerate_plans


def row_options(group):
    tasks = {w: r.jobs.task(group, item={"width": w, "changed": True}) for w in (1, 2, 8, 16)}
    valid = {w: set(enumerate_plans(job)) for w, job in tasks.items()}
    a, = valid[1]
    b, = valid[2] - valid[1]
    rows = sorted(tasks[1]["streams"], key=lambda item: item["stream"])
    answers = set()
    for value in range(128):
        vector = f"{value:07b}"
        if vector in valid[1]:
            continue
        amount = sum(row["amount"] for i, row in enumerate(rows) if vector[i] == "1")
        charge = sum(row["prices"]["filter_then_replay" if vector[i] == "1" else "replay_then_filter"]
                     for i, row in enumerate(rows))
        answers.add((charge, int(amount == tasks[1]["target"]), int(vector == b),
                     int(vector in valid[8] & valid[16]),
                     (value ^ int(a, 2)).bit_count(), (value ^ int(b, 2)).bit_count()))
    return answers


def extrema(groups, column):
    # One pass per group, with the option of skipping the current sheet.
    best = {(0, 0): (0, 0)}
    for group in groups:
        later = dict(best)
        for (n, cost), (lo, hi) in best.items():
            if n == 3:
                continue
            for fee, value in {(p[0], p[column]) for p in group}:
                key = n + 1, cost + fee
                old_lo, old_hi = later.get(key, (99, -1))
                later[key] = min(lo + value, old_lo), max(hi + value, old_hi)
        best = later
    return list(best[3, 90])


class TestRejectionBounds(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = r.calculate()
        cls.sheet_sets = [row_options(g) for g in r.awm64_design.replica()["schedule"]]

    def test_pooled_ranges_match_distinct_order_dp(self):
        limits = self.data["changed_31"]["ranges"]
        keys = ("amount_ok", "chosen_b", "also_valid_at_8_and_16", "edits_from_a", "edits_from_b")
        for col, key in enumerate(keys, start=1):
            self.assertEqual(limits[key], extrema(self.sheet_sets, col))
        self.assertEqual([limits[k] for k in keys], [[0, 3], [0, 1], [0, 3], [3, 15], [6, 19]])

    def test_witnesses_require_no_knowledge_of_which_sheets_failed(self):
        for options in self.sheet_sets:
            self.assertTrue(any(c == 30 and h and not b and wider
                                for c, h, b, wider, _, _ in options))
            self.assertTrue({28, 34} <= {p[0] for p in options if not p[1] and p[4] == 1})
            self.assertEqual({p[0] for p in options if p[2]}, {22})
            self.assertEqual({p[0] for p in options if p[1]}, {22, 24, 26, 28, 30, 32})
            self.assertTrue(all(p[2] == (p[0] == 22 and p[1]) for p in options))
            self.assertEqual(max(p[0] for p in options), 36)

    def test_original_price_facts_rejection(self):
        totals = self.data["checks_35"]
        self.assertEqual(totals["1-stable"]["charge"], 20)
        self.assertEqual(totals["1-stable"]["ranges"]["amount_ok"], [0, 0])
        for entry in totals.values():
            self.assertEqual(entry["ranges"]["chosen_b"], [0, 0])
        self.assertEqual(totals["1-changed"]["ranges"]["edits_from_b"], [3, 6])

    def test_impossible_aggregate_is_rejected(self):
        with self.assertRaises(ValueError):
            r.bounds(r.pools({r.Profile(22, 1, 1, 1, 6, 0)}, 3, 90))

    def test_published_snapshot(self):
        path = Path(r.__file__).with_name("forced-rejections.json")
        self.assertEqual(json.loads(path.read_bytes()), self.data)
