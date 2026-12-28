"""Synthetic and exhaustive tests of anonymous reader/writer contrasts."""

from itertools import product
from unittest import TestCase

from rigidity_benchmark.rollup_writer_reader import CELLS, ROLES, effects, summarize, support, synthetic


def panel(*values):
    return dict(zip(CELLS, values, strict=True))


OLD = dict.fromkeys(CELLS, "A")
CHEAP = dict.fromkeys(CELLS, "B")


class Crossing(TestCase):
    def test_identical_diagonals_allow_four_different_explanations(self):
        expected = {"writer": (1, 1, 2, 0, 0), "reader": (1, -1, 0, 2, 0),
                    "only_35_pair": (1, 0, 1, 1, 1), "either": (1, 0, 1, 1, -1)}
        for label, report in synthetic().items():
            self.assertEqual(report["strict"]["delivered_a"], expected[label])
            self.assertEqual(report["repriced"]["paid_contrasts"], tuple(12*v for v in expected[label]))

    def test_every_binary_matrix_and_price_direction(self):
        for bits in product((0, 1), repeat=6):
            choices = panel(*("A" if v else "B" for v in bits))
            result = effects(bits)
            self.assertEqual(support(choices), {result})
            d, off, w, r, interaction = result
            self.assertEqual(w+r, 2*d)
            self.assertEqual(w-r, 2*off)
            self.assertEqual(interaction, bits[1]-bits[2]-bits[4]+bits[5])
            report = summarize([(choices, choices)])
            for condition, gap in (("original", -12), ("repriced", 12)):
                self.assertEqual(report[condition]["paid_contrasts"], tuple(gap*v for v in result))

    def test_every_partial_observation_has_exact_joint_support(self):
        for pattern in product(("A", "B", "unknown"), repeat=6):
            possible = {effects(v) for v in product((0, 1), repeat=6)
                        if all(ch == "unknown" or int(ch == "A") == b
                               for ch, b in zip(pattern, v, strict=True))}
            self.assertEqual(support(panel(*pattern)), possible)

    def test_one_lost_control_changes_both_arms_together(self):
        row = dict(CHEAP, **{"35_facts": "unknown"})
        self.assertEqual(support(row), {(0, 0, 0, 0, 0), (-1, 1, 0, -2, 0)})
        # The writer difference remains known even if both controls are unknown.
        pair = summarize([(OLD, dict(row, **{"31_facts": "unissued"}))])
        bounds = pair["repriced"]["delivered_a_bounds"]
        self.assertEqual(bounds["twice_writer"], (0, 0))
        self.assertEqual(bounds["twice_reader"], (-2, 2))
        self.assertIsNone(pair["repriced"]["paid_contrasts"])

    def test_reader_baseline_can_differ_with_identical_raw_rates(self):
        # Identical workflow responses. Only the 3.5 facts choice was A.
        result = effects((1, 1, 1, 0, 1, 1))
        self.assertEqual(result, (-1, 1, 0, -2, 0))

    def test_miss_is_not_a_cheap_delivery_or_a_missing_observation(self):
        cells = [dict(CHEAP, **{"35_from35": k}) for k in ROLES[2:]]
        answer = summarize(zip([OLD]*3, cells))
        self.assertEqual(answer["strict"], dict(eligible=0, assigned=3, delivered_a=None))
        r = answer["repriced"]
        self.assertEqual(r["outcomes"], dict(A=0, B=15, miss=1, unknown=1, unissued=1))
        self.assertEqual(r["delivered_a_bounds"]["diagonal"], (0, 2))
        self.assertIsNone(r["paid_contrasts"])

    def test_stable_choice_failure_is_separate_from_repriced_loss(self):
        changed = dict(CHEAP, **{"35_from35": "A"})
        r = summarize([(CHEAP, changed), (OLD, changed)])
        self.assertEqual(r["strict"]["eligible"], 1)
        self.assertEqual(r["strict"]["delivered_a"].diagonal, 1)
        self.assertEqual(r["repriced"]["paid_contrasts"].diagonal, 24)

    def test_reject_missing_extra_or_free_text_fields(self):
        for item in (dict(OLD, extra="A"), {}, dict(OLD, **{"35_facts": "pending"})):
            with self.assertRaises(ValueError):
                summarize([(OLD, item)])
        with self.assertRaises(ValueError):
            summarize([])
