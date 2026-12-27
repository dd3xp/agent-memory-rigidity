from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from rigidity_benchmark import pick52_design as design
from rigidity_benchmark import pick52_price_ranks as ranks


def display_charges(spec):
    rows = spec["options"]
    choices = product(*(rows[g] for g in "ABC"))
    return {tuple(x[0] for x in c): sum(x[2] for x in c)
            for c in choices if abs(sum(x[1] for x in c)) <= spec["max_abs_error"]}


class PriceRankTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads(ranks.SOURCE.read_bytes())

    def test_all_displayed_labels_and_prices(self):
        for g in self.plan["schedule"]:
            for c, m in product((False, True), repeat=2):
                for limit in g["limits"]:
                    before = design.display(g, design.roster(g, c, m), limit)
                    for cue in ranks.CUES:
                        after = design.display(g, ranks.quote_rows(g, c, m, cue), limit)
                        for name in "ABC":
                            before_rows = [row[:2] for row in before["options"][name]]
                            after_rows = [row[:2] for row in after["options"][name]]
                            self.assertEqual(before_rows, after_rows)
                        self.assertEqual(display_charges(before), display_charges(after))

    def test_rank_and_minimum_sets(self):
        for g in self.plan["schedule"]:
            for m in (False, True):
                a, b = [ranks.quote_rows(g, True, m, cue) for cue in ranks.CUES]
                self.assertTrue(all(all(p < 8 for _, p in row[1:]) for row in a))
                self.assertEqual(ranks.beyond_old(b, True), [4, 5, 1])
                self.assertEqual(ranks.minima(a), ranks.minima(b))
                self.assertEqual(len(ranks.minima(a)), 20)
                for cue, changed in zip(ranks.CUES, (a, b), strict=True):
                    stable = ranks.quote_rows(g, False, m, cue)
                    for x, y in zip(stable, changed, strict=True):
                        self.assertEqual(x, [[e, 12-p] for e, p in y])

    def test_rejected_costs_do_change(self):
        preview = ranks.qualify(self.plan)
        self.assertEqual(preview["cases"], 60)
        for row in preview["tables"]:
            self.assertEqual(row["altered_rejection_bills"], 1406)
            for c in row["panels"]:
                self.assertEqual(c["independent_minimum_hits"], [0, 0] if row["changed"] else [1, 0])

    def test_reject_bad_condition_and_roster_drift(self):
        with self.assertRaises(ValueError):
            ranks.quote_rows(self.plan["schedule"][0], True, True, "unknown")
        altered = deepcopy(self.plan)
        altered["schedule"][0]["limits"][-1] += 2
        with self.assertRaises(ValueError):
            ranks.qualify(altered)
