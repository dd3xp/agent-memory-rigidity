"""Independent checks of information timing and anonymous v64 bounds."""
from collections import Counter, defaultdict
from itertools import permutations, product
import json
from pathlib import Path
import unittest

from research.paper import mixed_warning as mw

S, A, B, C = mw.SINGLE, mw.LOW, mw.MID, mw.DESIGN[16]


def replay(order, flagged, failed):
    """Direct chronological scan of synthetic jobs without suffix masks."""
    blind = set()
    certified = set()
    seen_charge = seen_cheaper = False
    for job in order:
        if seen_charge:
            blind.add(job)
        if seen_cheaper:
            certified.add(job)
        if job == S and not failed:
            seen_charge = True
        elif job != S and job & flagged:
            seen_charge = seen_cheaper = True
    return certified, blind, blind - certified


def exhaustive(classes, schedule, index):
    """Small invented table. Assign every slot, with no capped DP recurrence."""
    rows = defaultdict(list)
    for meanings in set(permutations(classes.elements())):
        for decline in range(classes.total()):
            gain = lost_room = hits = multi = quiet = 0
            vacancies = Counter()
            for k, (order, (harm, flagged)) in enumerate(zip(schedule.elements(), meanings)):
                selected = replay(order, flagged, k == decline)[index]
                if S in selected:
                    lost_room += 1
                    gain += int(k == decline)
                for j in selected - {S}:
                    hits += bool(harm & j)
                    multi += 1
                    quiet += not flagged
                    if not j & flagged:
                        vacancies[j] += 1
            key = (gain, lost_room, min(1, vacancies[A]), min(2, vacancies[B]))
            rows[key].append((hits, multi, quiet))
    return {k + tuple(x for col in zip(*v) for x in (min(col), max(col)))
            for k, v in rows.items()}


class MixedWarningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mw.calculate()

    def test_synthetic_online_rules(self):
        for order, flags, failed in product(permutations([A, S, B, C]), range(8), (False, True)):
            expected = replay(order, flags, failed)
            for mode, cut in zip(mw.RULES, expected, strict=True):
                self.assertEqual(mw.selected(mode, order, flags, failed), sum(cut))
            self.assertEqual(expected[0] & {S}, expected[1] & {S})
            self.assertTrue(expected[0] <= expected[1])
            self.assertNotIn(order[0], expected[1])

    def test_declined_single_cannot_signal(self):
        for mode in mw.RULES:
            self.assertEqual(0, mw.selected(mode, (S, B, A, C), 0, True))
        self.assertEqual(mw.selected("bill_only_extra", (S, B, A, C), A, False), B + A)
        self.assertEqual(mw.selected("certificate", (B, A, C, S), A, False), C + S)

    def test_reduced_table_against_exhaustive_assignment(self):
        classes = Counter({(0, 0): 2, (B, B | A): 1, (A | B | C, A | B | C): 1, (C, C): 1})
        schedule = Counter({(S, B, A, C): 2, (C, S, B, A): 1,
                            (A, B, C, S): 1, (B, C, S, A): 1})
        for j, rule in enumerate(mw.RULES):
            self.assertEqual(mw.transport(classes, schedule, rule), exhaustive(classes, schedule, j))

    def test_capacity_and_noncoincident_single_rejections(self):
        events = [(A, 2, 1), (B, 2, 0), (B, 4, 1)]
        self.assertEqual(list(mw.adjustments(1, 1, 0, 0, events)), [(-6, 1, 0)])
        self.assertEqual(set(mw.adjustments(0, 0, 0, 1, events)), {(0, 0, 0), (-2, 0, 0), (-4, 0, 1)})
        self.assertIn((-12, 0, 2), mw.adjustments(1, 2, 1, 2, events))

    def test_unknown_answer_remains_unassigned(self):
        x = self.data["gemini31"]
        self.assertEqual(x["reference_observed"][mw.P]["observed"], 127)
        observed = x["no_signal_on_missing"]
        self.assertEqual((observed["facts_delivered"], observed["matched_facts_loss"]), (124, 3234))
        self.assertEqual(observed["bill_saved_vs_facts"], [48, 56])
        self.assertEqual(observed["bill_multi_withdrawn"], 3*9+2*6+10)
        unknown = x["conditional_full_bounds"]
        self.assertEqual(unknown["would_warn"]["bill"]["multi_withdrawn"], [49, 51])
        self.assertEqual(unknown["would_warn"]["certificate"]["extra_vs_self"], [0, 30])
        self.assertEqual(unknown["no_warning"]["bill"]["extra_vs_self"], [0, 8])
        self.assertEqual(unknown["no_warning"]["certificate"]["extra_vs_self"], [0, 0])
        for branch in unknown.values():
            for rule in ("bill", "certificate"):
                self.assertGreaterEqual(branch[rule]["saved_vs_facts"][0], 14)
                self.assertEqual(branch["avoided"], 0)

    def test_bounds_and_matched_differences(self):
        self.assertEqual(self.data["forced_position_counts"], [9, 6, 10, 7])
        x = self.data["gemini35"]
        cert, bill, extra = (x[k] for k in mw.RULES)
        self.assertEqual(cert["multi_withdrawn"], [10, 16])
        self.assertEqual(bill["multi_withdrawn"], [46, 64])
        self.assertEqual(extra["multi_withdrawn"], [30, 49])
        self.assertEqual(extra["multi_withdrawn_no_multi_warning_history"], [22, 48])
        self.assertEqual(extra["singles_withdrawn"], [0, 0])
        self.assertEqual(extra["avoided"], [0, 8])
        self.assertEqual(extra["saved_loss"], [-48, 96])
        self.assertEqual(cert["saved_loss_vs_facts"], [-110, -18])
        self.assertEqual(bill["saved_loss_vs_facts"], [-110, 66])
        self.assertGreater(cert["avoided"][0] / cert["multi_withdrawn"][1],
                           bill["avoided"][1] / bill["multi_withdrawn"][0])
        for mode in (cert, bill, extra):
            values = [x + int(d)*20 for d, ends in mode["fee_savings_by_delivery_change"].items()
                      for x in ends]
            self.assertEqual([min(values), max(values)], mode["saved_loss"])

    def test_break_even_costs_use_consistent_delivery_counts(self):
        cert = self.data["gemini35"]["certificate"]
        deltas = cert["fee_savings_by_delivery_change"]
        for penalty in range(120):
            vs_self = [fee + int(d)*penalty for d, ends in deltas.items() for fee in ends]
            vs_facts = [x - 192 + 2*penalty for x in vs_self]
            self.assertEqual(min(vs_self) > 0, penalty < 34)
            self.assertEqual(max(vs_facts) > 0, penalty > 26)
            self.assertLess(min(vs_facts), 0)

    def test_timing_and_snapshot(self):
        m = self.data["gemini35"]["timing_comparison"]
        self.assertEqual(m["first_harms"], [7, 8])
        self.assertEqual(m["additional_checks_vs_certificate"], [40, 72])
        self.assertEqual(m["saved_loss_vs_certificate"], [82, 174])
        self.assertEqual(json.loads((Path(mw.__file__).with_name("mixed-warning.json")).read_bytes()),
                         self.data)
