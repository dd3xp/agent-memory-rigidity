"""Verify finite reweightings on aggregate and synthetic tables, without any row logs."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, permutations, product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import shared_history as study


# Synthetic membership counts forced by the three aggregate overlap margins.
# Positions are exchangeable. None is associated with a real history.
PATTERNS = [(1, 1, 1)] * 4 + [(1, 0, 1)] + [(0, 1, 0)] * 2 + [(0, 0, 1)] + [(0, 0, 0)] * 24


def distinct_masks(k, missed):
    """Keep one representative of each membership signature."""
    seen = set()
    possible = [i for i, v in enumerate(PATTERNS) if v[k] == 0]
    for chosen in combinations(possible, missed):
        mask = tuple(PATTERNS[i] for i in chosen)
        if mask not in seen:
            seen.add(mask)
            yield chosen


def enumerate_losses(draws, x, y, z):
    bad = triple = extra = count = 0
    for i, j, k in draws:
        total = x[i] + y[j] + z[k]
        bad += total > 22
        triple += total == 36
        extra += total
        count += 1
    return bad, triple, Fraction(extra, count)


class TestSharedHistory(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.calculate()
        cls.rows = cls.report["gemini35"]

    def test_snapshot(self):
        path = Path(study.__file__).with_name("shared-history.json")
        self.assertEqual(json.loads(path.read_bytes()), self.report)
        self.assertEqual(self.rows["loss_saved_before_extra_shows"], 22)
        self.assertEqual(self.rows["mean_loss_relative_to_facts_all_three"], "-137/8")

    def test_without_overlap_information(self):
        counts = self.rows["independent_draws"]
        totals = enumerate_losses(product(range(32), repeat=3),
                                  [12] * 5 + [-22] + [0] * 26,
                                  [12] * 6 + [-24, -2] + [0] * 24,
                                  [12] * 6 + [0] * 26)
        self.assertEqual(totals, (counts["strictly_worse"], counts["triple"], Fraction(39, 8)))
        self.assertEqual(counts["draws"], 32**3)
        self.assertEqual(counts["tied"], 5 * 6)

    def test_all_admissible_residual_placements(self):
        shared, distinct = set(), set()
        for (a,), (b, c) in product(distinct_masks(0, 1), distinct_masks(1, 2)):
            # For the strict >22 threshold either negative 8-width value
            # disqualifies that draw. Swapping b,c cannot change the result.
            x, y, z = ([12 * bit for bit in bucket] for bucket in zip(*PATTERNS))
            x[a], y[b], y[c] = -22, -24, -2
            shared.add(enumerate_losses(((i, i, i) for i in range(32)), x, y, z))
            distinct.add(enumerate_losses(permutations(range(32), 3), x, y, z))
        for key, possible in (("same_history", shared), ("distinct_histories", distinct)):
            observed = self.rows[key]
            bad, triple, mean = map(set, zip(*possible))
            self.assertEqual(observed["strictly_worse_count_bounds"], [min(bad), max(bad)])
            self.assertEqual({observed["triple"]}, triple)
            self.assertEqual({Fraction(39, 8)}, mean)
        self.assertEqual(self.rows["distinct_histories"]["draws"], 32 * 31 * 30)

    def test_unknown_reply_does_not_produce_recurrence(self):
        self.assertEqual(self.report["gemini31"],
                         dict(observed=95, missing=1, observed_switches=0,
                              max_if_completed=1, max_in_two_or_more_widths=0))

    def test_ambiguous_bills_rejected(self):
        data = json.loads((study.SOURCE / "main-aggregates.json").read_bytes())
        branch = data["models"]["gemini-3.5-flash-lite"]
        bad = deepcopy(branch)
        pair = bad["scientific"]["assigned"]["cells"]["8-changed"]["versus_facts"]["procedure"]
        pair["lower"] = 2
        with self.assertRaises(ValueError):
            study.cost_changes(bad, "8-changed")
        with self.assertRaises(ValueError):
            study.cost_changes(branch, "8-stable")
