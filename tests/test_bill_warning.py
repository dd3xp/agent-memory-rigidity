"""Independent checks of a bill-triggered choice on anonymous v64 tables."""
from collections import Counter
from fractions import Fraction
from itertools import permutations, product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import bill_warning as study


class BillWarningTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.calculate()
        cls.main = cls.report["gemini35"]

    def test_snapshot(self):
        path = Path(study.__file__).with_name("bill-warning.json")
        self.assertEqual(json.loads(path.read_bytes()), self.report)
        self.assertEqual(self.main["scheduled_order_counts"],
                         {"2-8-16": 8, "2-16-8": 7, "8-2-16": 7,
                          "8-16-2": 4, "16-8-2": 5, "16-2-8": 1})

    def test_histogram_cannot_be_decoded_with_other_old_choices(self):
        raw = json.loads((study.SOURCE / "main-aggregates.json").read_bytes())
        data = raw["models"]["gemini-3.5-flash-lite"]
        self.assertEqual(study.warning_counts(data), [24, 2, 2, 4])
        data["scientific"]["assigned"]["cells"]["8-changed"]["totals"]["awm_lm"]["old"] = 1
        with self.assertRaises(ValueError):
            study.warning_counts(data)

    def test_two_placements_from_the_two_histograms(self):
        # Independently expand anonymous counts, placing the one neutral
        # two-solution warning in every allowed multiplicity class.
        choices = []
        for size, n in enumerate(self.main["harms_per_history_histogram"][:3]):
            freq = self.main["harms_per_history_histogram"].copy()
            freq[size] -= 1
            freq[size + 1] += 1
            if n and freq == self.main["warnings_per_history_histogram"]:
                choices.append(size)
        self.assertEqual(choices, [1])
        self.assertEqual(self.main["compatible_warning_tables"], 2)
        self.assertEqual(self.main["additional_facts_fee_if_only_warnings_double_billed"], 144)

    def test_paid_first_block_and_random_history_comparison(self):
        two = self.main["hypothetical_two_first"]
        for name, n, hits in (("bill_two", 6, 10), ("paired_two", 5, 9)):
            row = two[name]
            self.assertEqual(row["histories_with_hits"], [n, n])
            self.assertEqual(row["avoided"], [hits, hits])
            self.assertEqual(row["withdrawn_without_hit"], [2*n-hits] * 2)
            self.assertEqual(row["matched_random_expected_hits"], [str(Fraction(12*n, 32))]*2)
            net = 12*12 - 2 - 4 - 20
            self.assertEqual(Fraction(row["matched_random_expected_savings"]), Fraction(net*n, 32))
            self.assertEqual(row["paid"][0], 776 + 2*776 - hits*12)
        self.assertEqual(two["bill_two"]["saved_fees_by_lost_delivery_count"],
                         {"0": [118, 120], "1": [114, 116]})
        self.assertEqual(two["paired_two"]["saved_fees_by_lost_delivery_count"],
                         {"0": [106, 108], "1": [104]})

    def test_no_future_bill_can_trigger_a_past_withdrawal(self):
        for order in permutations((1, 2, 4)):
            for cards in product((0, 1, 2), repeat=3):
                # 0 clear, 1 neutral warning, 2 harmful warning
                harm = sum(b for b, x in zip(order, cards) if x == 2)
                warning = sum(b for b, x in zip(order, cards) if x)
                for mode in ("first_bill", "bill_two", "paired_two"):
                    suspended = False
                    hits = spent = 0
                    for bit, card in zip(order, cards):
                        if suspended:
                            spent += 1
                            hits += int(card == 2)
                        elif mode == "first_bill" or bit == 4:
                            suspended = card == 2 or (card == 1 and mode != "paired_two")
                    t = study.contribution(harm, warning, order, mode)
                    self.assertEqual((t.avoided, 2*t.after_first+t.after_second), (hits, spent))

    def test_anonymous_schedule_capacity_is_respected(self):
        # Three active classes, but only one may see the cheap-width test first.
        early, late = (4, 2, 1), (2, 1, 4)
        layout = Counter({(7, 7): 2, (5, 5): 1, (0, 0): 29})
        freq = Counter({early: 1, late: 31})
        actual = study.possible_counts(layout, freq, "bill_two")
        expected = set()
        for seq in product((early, late), repeat=3):
            if seq.count(early) <= 1:
                t = study.Count()
                for h, order in zip((7, 7, 5), seq):
                    t = t.plus(study.contribution(h, h, order, "bill_two"))
                expected.add(t)
        self.assertEqual(actual, expected)
        self.assertEqual(max(t.avoided for t in actual), 2)

    def test_schedule_extremes_agree_with_unavoidable_first_bills(self):
        row = self.main["scheduled"]["first_bill"]
        self.assertEqual(row["avoided"], [17-8, 17-7])
        self.assertEqual(row["withdrawn"], [2*4+2, 2*8])
        self.assertEqual(row["loss_saved_vs_self"], [9*12-2-2-4-40, 10*12])
        self.assertEqual(row["extra_loss_vs_facts"], [196-40-120, 196-40-60])
        self.assertLessEqual(Fraction(row["matched_random_expected_hits"][1]),
                             Fraction(8*(17-4), 32))
        self.assertEqual(self.main["scheduled"]["bill_two"]["avoided"], [0, 10])

    def test_random_suffix_range_by_unordered_synthetic_counts(self):
        # Four triples always trigger immediately. The four remaining active
        # classes can be enumerated in 2 * 6**4 steps, without dynamic programming.
        schedule = json.loads((study.SOURCE.parent / "release-v47-openness" /
                               "plan.json").read_bytes())
        orders = Counter(tuple(x["width"] for x in g["sequence"][1::2]
                               if x["changed"] and x["width"] > 1)
                         for g in schedule["schedule"])
        hits, random_num, withdraw = set(), set(), set()
        patterns = ({2, 16}, {8}, {8}, {16})
        for seq in product(orders, repeat=4):
            if not Counter(seq) <= orders:
                continue
            for neutral in (1, 3):
                cuts = [2]*4
                saved = 8
                targets = [4, 4]
                for i, (cols, obs) in enumerate(zip(seq, patterns)):
                    flagged = obs | ({2} if i == neutral else set())
                    start = min(cols.index(x) for x in flagged)
                    cuts.append(2 - start)
                    saved += len(obs.intersection(cols[start+1:]))
                    for j in range(2):
                        targets[j] += int(cols[j+1] in obs)
                hits.add(saved)
                withdraw.add(sum(cuts))
                random_num.add(cuts.count(2)*targets[0] + (8-cuts.count(0))*targets[1])
        row = self.main["scheduled"]["first_bill"]
        self.assertEqual(sorted(hits), row["avoided"])
        self.assertEqual([min(withdraw), max(withdraw)], row["withdrawn"])
        self.assertEqual([str(Fraction(n, 32)) for n in (min(random_num), max(random_num))],
                         row["matched_random_expected_hits"])

    def test_cannot_put_two_off_width_eight_fees_in_one_slot(self):
        events = ((4, 2, 1), (2, 2, 0), (2, 4, 1))
        t = study.Count(mid_residual=1)
        self.assertEqual(set(study.adjustments(t, events)), {(0, 0), (2, 0), (4, 1)})

    def test_31_missing_trigger_kept_unknown(self):
        row = self.report["gemini31"]
        self.assertEqual(row["observed_by_width"], [31, 32, 32])
        self.assertEqual(row["missing_two"], 1)
        self.assertEqual(row["later_harms_preventable"], 0)
        self.assertEqual(row["later_fee_savings_if_missing_triggers"], [-8, 0])
