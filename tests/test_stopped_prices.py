from copy import deepcopy
from itertools import product
from unittest import TestCase

from research.paper.rebuild import reconstruct
from research.paper.partial_pairs import tabulate
from research.paper.stopped_prices import (
    CATEGORIES, FIELDS, attainable_decisions, by_width, invoice_limits, manuscript_table, summarize,
)


def synthetic():
    profile = []
    for price, ledger, w in product(("stable", "reversed"), ("flat", "growing"), (1, 2, 3, 4)):
        x = dict.fromkeys(FIELDS, 0)
        x.update(schedule=price, ledger=ledger, width=w, planned=6, joint=6, complete=6)
        for arm in ("note", "off"):
            for k in ("observed", "best", "old", "delivered"):
                x[arm+"_"+k] = 6
        if price == "reversed" and ledger == "growing" and w > 1:
            x.update(note_old=2, note_best=4, off_old=0, gap=24)
        profile.append(x)
    matrix = {r: dict.fromkeys(CATEGORIES, 0) for r in CATEGORIES}
    matrix["old"]["best"] = 6
    matrix["best"]["best"] = 12
    return dict(authors=6, profile=profile, joint_choices=matrix)


class FixedStop(TestCase):
    def test_compatibility_checks_direction_and_threshold_on_the_same_table(self):
        def verdict(a, b, missing):
            return attainable_decisions(tabulate([("old", "other")]*a + [("other", "old")]*b
                                                  + [("unobserved", "unobserved")]*missing))

        self.assertEqual(verdict(6, 0, 1), dict(some_tables_pass=True, all_tables_pass=False))
        self.assertEqual(verdict(10, 0, 1), dict(some_tables_pass=True, all_tables_pass=True))
        self.assertEqual(verdict(0, 10, 1), dict(some_tables_pass=False, all_tables_pass=False))
        self.assertEqual(verdict(2, 0, 3), dict(some_tables_pass=False, all_tables_pass=False))

    def test_same_draw_cannot_be_counted_once_full_and_once_partial(self):
        with self.assertRaisesRegex(ValueError, "one status"):
            reconstruct(include_replication=True, include_interrupted=True)

    def test_invoice_limits_match_every_extreme_of_missing_choices(self):
        for a, b in product([0, 4, 12], repeat=2):
            possible = []
            for i, j, k, l in product([0, 2, 10, 12, None], repeat=4):
                charges = [(a, i), (j, b), (k, l), (None, i), (a, b)]
                possible.append(sum(x-y for x, y in charges if None not in (x, y)))
            self.assertEqual([min(possible), max(possible)], invoice_limits(5, a-b, 1, (1, a), (1, b)))

    def test_full_match_and_observed_but_rejected_control(self):
        x = synthetic()
        info = summarize(x)
        self.assertEqual((info["complete"], info["observed"]), (96, 192))
        self.assertEqual(info["summed_joint_cost_limits"], [72, 72])
        self.assertEqual(info["old_limits"]["possible_complete_table_tails"], ["1/32"]*2)
        x["profile"][0].update(gain=1, joint=5, off_delivered=5, off_best=5, off_old=5)
        self.assertIn("30/30 | 30/30 | 29/30 | 29 | 0 |", manuscript_table(summarize(x)))

    def test_unseen_arms_are_not_rejections(self):
        data = synthetic()
        data["profile"][-1].update(complete=3, joint=3, gap=12, note_old=2, note_best=2,
                                   note_alone=1, note_alone_delivered=1, note_alone_excess=12,
                                   off_alone=1, off_alone_delivered=1, off_best=4,
                                   note_observed=4, note_delivered=4, off_observed=4, off_delivered=4)
        matrix = data["joint_choices"]
        matrix["old"].update(best=5, unobserved=1)
        matrix["best"]["best"] = 10
        matrix["unobserved"].update(best=1, unobserved=1)
        partial = summarize(data)
        self.assertEqual(partial["old_limits"]["net_counts"], list(range(4, 9)))
        self.assertEqual(partial["old_limits"]["unobserved"], 4)
        self.assertEqual(partial["summed_joint_cost_limits"], [48, 96])
        self.assertEqual(partial["complete"], 93)
        blocked = by_width(data)
        self.assertEqual(blocked["4"], dict(planned=6, paired=3, net=[0, 4], gap=[0, 48]))
        self.assertEqual(blocked["2"], dict(planned=6, paired=6, net=[2, 2], gap=[24, 24]))
        for key, value in (("note_alone_excess", 10), ("note_best", 3), ("gap", 0)):
            bad = deepcopy(data)
            bad["profile"][-1][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(bad)

    def test_missing_width_wrong_fee_and_hidden_slot(self):
        for key, value in (("joint", 4), ("gap", 12), ("note_old", 0), ("width", 2), ("slot", 1)):
            data = synthetic()
            data["profile"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                summarize(data)
