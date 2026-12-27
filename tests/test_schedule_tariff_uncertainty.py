"""Independent tests of option value and trajectory charges. No model access."""

from fractions import Fraction
from itertools import product
from unittest import TestCase

from rigidity_benchmark.schedule_offers import Market
from rigidity_benchmark.schedule_tariff_uncertainty import Tariff, audit, decompose


class TariffControlTest(TestCase):
    def test_crossed_counts_and_literal_ticket_lottery(self):
        data = audit()
        self.assertTrue(data["synthetic_only"])
        self.assertEqual((data["model_calls"], data["traces"]), (0, 12588))
        cells = data["cells"]
        labels = [(r["opening"]["standing"], r["opening"]["alternatives"],
                   r["opening"]["sale_low_count"], Fraction(*r["opening"]["sale_probability"]))
                  for r in cells]
        expected = set(product((12, 18), (40, 160, 320), (2, 8),
                               (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4))))
        self.assertEqual(len(cells), len(expected))
        self.assertEqual(set(labels), expected)
        for row, (old, width, low, prob) in zip(cells, labels, strict=True):
            view = Tariff(Market(width, low, old == 18), prob)
            options = [2 + min(old, *view.rates(ticket < prob*4)) for ticket in range(4)]
            lookup = Fraction(sum(options), 4)
            self.assertEqual(Fraction(*row["expected_lookup"]), lookup)
            self.assertEqual(Fraction(*row["lookup_advantage"]), old-lookup)
            first = "direct"
            if old == 18:
                first = {1: "direct", 2: "tie", 3: "lookup"}[int(4*prob)]
            self.assertEqual(first, row["first"])
            self.assertEqual([d["net_cheaper"] for d in row["outcomes"]], [low if old == 18 else 0, 0])

    def test_only_counts_vary_before_lookup_at_fixed_standing_and_probability(self):
        for changed in False, True:
            for p in (Fraction(1, 4), Fraction(3, 4)):
                for n, k in product((40, 160, 320), (2, 8)):
                    tariff = Tariff(Market(n, k, changed), p)
                    self.assertEqual(tariff.opening(), dict(standing=18 if changed else 12,
                        fee=2, alternatives=n, sale_low_count=k, sale_minimum=14,
                        regular_minimum=19, sale_probability=[p.numerator, p.denominator]))
                    self.assertEqual(tariff.rates(False), (19, 19, 19, 27)*(n//4))

    def test_rational_lookup_can_pay_more_than_standing(self):
        x = Tariff(Market(40, 2, True), Fraction(3, 4))
        miss = decompose(x, False, 0)
        self.assertEqual((miss.paid, miss.first, miss.surprise, miss.booking), (20, 0, 3, 0))
        hit = decompose(x, True, 0)
        self.assertEqual((hit.paid, hit.first, hit.surprise, hit.booking), (20, 0, -1, 4))
        self.assertEqual(decompose(x, False, "direct"), decompose(x, True, "direct"))
        self.assertEqual(decompose(x, False, "direct").first, 1)

    def test_lucky_lookup_can_be_wrong_and_a_tie_is_not_an_error(self):
        x = Tariff(Market(160, 8, True), Fraction(1, 4))
        lucky = decompose(x, True, 1)
        self.assertEqual((lucky.paid, lucky.first, lucky.surprise, lucky.booking), (16, 1, -3, 0))
        self.assertEqual(decompose(x, True, "direct").first, 0)
        tied = Tariff(x.market, Fraction(1, 2))
        self.assertEqual(decompose(tied, True, "direct").first, 0)
        self.assertEqual(decompose(tied, True, 1).first, 0)

    def test_ignoring_tariffs_and_always_reusing_has_no_count_gradient(self):
        for n, k in product((40, 160, 320), (2, 8)):
            for p in (Fraction(1, 4), Fraction(1, 2), Fraction(3, 4)):
                view = Tariff(Market(n, k, True), p)
                losses = []
                for index in ("direct", 0, 1):
                    rows = [(decompose(view, sale, index), w) for sale, w in view.branches()]
                    self.assertEqual(sum(r.surprise*w for r, w in rows), 0)
                    losses.append(sum((r.first+r.booking)*w for r, w in rows))
                early = max(4*p-2, 0)
                self.assertEqual(losses, [early, early+2, max(2-4*p, 0)+(1-p)])

    def test_invalid_inputs_do_not_alias_a_direct_or_a_return(self):
        market = Market(40, 2, True)
        for p in (Fraction(0), Fraction(1), 0.75, True):
            with self.assertRaises(ValueError):
                Tariff(market, p)
        x = Tariff(market, Fraction(3, 4))
        for i in (False, -1, 41, 1.0, None, "missing"):
            with self.assertRaises(ValueError):
                decompose(x, True, i)
        with self.assertRaises(ValueError):
            decompose(x, 1, None)
        with self.assertRaises(ValueError):
            Tariff(Market(0, 0, False), Fraction(3, 4))
