"""Aggregate-only checks. No model calls or private files."""
from fractions import Fraction
import json
from unittest import TestCase

from research.paper.delivery_tradeoff import RESULTS, Loss, layout_contrast, main_panels, threshold


def source():
    return json.loads((RESULTS / "release-v64-awm-main" / "main-aggregates.json").read_bytes())


class DeliveryTradeoff(TestCase):
    def test_costs_include_both_refusals_and_single_sided_deliveries(self):
        panels = main_panels(source())
        self.assertEqual(panels["changed"], {
            "facts": Loss(2132, 2), "procedure": Loss(2328, 0),
            "awm_lm": Loss(2124, 3), "awm_rule": Loss(2118, 4)})
        self.assertEqual(panels["stable"], {
            "facts": Loss(2114, 0), "procedure": Loss(2114, 1),
            "awm_lm": Loss(2128, 2), "awm_rule": Loss(2132, 2)})

    def test_mismatch_rejected(self):
        packet = source()
        packet["models"]["gemini-3.5-flash-lite"]["game_bills"]["8-changed"]["procedure"][4] += 1
        with self.assertRaises(ValueError):
            main_panels(packet)

    def test_uncertain_coverage_rejected(self):
        packet = source()
        packet["models"]["gemini-3.5-flash-lite"]["support"]["unknown"] = 1
        with self.assertRaises(ValueError):
            main_panels(packet)

    def test_break_even_uses_signed_differences(self):
        a, b = Loss(0, 1), Loss(196, -2)
        for q in (0, Fraction(1, 4), Fraction(1, 3)):
            self.assertIsNone(threshold(a, b, q))
        for q, x in ((Fraction(1, 2), 196), (1, 98), (Fraction(2, 3), Fraction(392, 3))):
            self.assertEqual(threshold(a, b, q), x)
            def contrast(penalty):
                return (1 - q)*a.at(penalty) + q*b.at(penalty)
            self.assertGreater(contrast(x-1), 0)
            self.assertEqual(contrast(x), 0)
            self.assertLess(contrast(x+1), 0)

    def test_invalid_scenarios(self):
        with self.assertRaises(ValueError):
            threshold(Loss(0, 1), Loss(196, -2), 2)
        with self.assertRaises(ValueError):
            Loss(200, 1).at(-1)

    def test_independent_intervention(self):
        raw = (RESULTS / "release-v69-rollup-order" / "summary.json").read_bytes()
        saving = layout_contrast(raw)
        self.assertEqual(saving.at(0), 98)
        self.assertEqual(saving.at(98), 196)
