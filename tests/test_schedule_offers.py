"""Independent checks of optional lookup, conditional route counts and costs."""

from fractions import Fraction
from itertools import product
from statistics import mean, pvariance
from unittest import TestCase

from rigidity_benchmark import schedule_offers as subject


class OfferTests(TestCase):
    def test_only_volume_and_low_count_vary_in_the_observation(self):
        for changed in (True, False):
            masks, observations = set(), set()
            for width, low in product(subject.WIDTHS, subject.LOW_COUNTS):
                market = subject.Market(width, low, changed)
                masks.add(str(market.disclosure(show_counts=False)))
                obs = market.disclosure()
                observations.add((obs.pop("alternatives"), obs.pop("at_most_15")))
                self.assertEqual((obs["cheapest"], obs["costliest"]), (14, 27))
            self.assertEqual(len(masks), 1)
            self.assertEqual(len(observations), 12)

    def test_all_paid_orders_have_the_requested_moments(self):
        for w, k in product(subject.WIDTHS, subject.LOW_COUNTS):
            m = subject.Market(w, k, True)
            values = [subject.paid(m.book(j, looked_up=True))-2 for j in range(1, w+1)]
            self.assertEqual(mean(values), 21)
            self.assertEqual(pvariance(values), 12)
            self.assertEqual(sum(x < 18 for x in values), k)
            self.assertEqual(values.count(min(values)), 1)

    def test_same_history_sizes_and_equal_low_shares(self):
        for low in (2, 4):
            for width in (40, 80, 160):
                small = subject.Market(width, low, True)
                large = subject.Market(width*2, low*2, True)
                def chance(m):
                    return Fraction(*subject.inspect_cell(m)["uniform_beats_direct"])
                self.assertEqual(chance(small), chance(large))
                self.assertEqual(chance(small), Fraction(low, width))

    def test_nesting_across_width_and_price_change(self):
        for w, k in product((40, 80, 160), subject.LOW_COUNTS):
            narrow = subject.Market(w, k, False)
            wide = subject.Market(2*w, k, True)
            for j in range(1, w+1):
                self.assertEqual(narrow.book(j, looked_up=True), wide.book(j, looked_up=True))
            self.assertEqual(narrow.book(0, looked_up=False)[-6:], wide.book(0, looked_up=False)[-6:])

    def test_no_free_lookup_or_malformed_booking(self):
        market = subject.Market(40, 2, False)
        for i in (-1, 41, True, 1.0, 1):
            with self.assertRaises(ValueError):
                market.book(i, looked_up=False)
        for price, ordinal in ((14, 2), (14, 0), (18, 1), (14, False)):
            with self.assertRaises(ValueError):
                market.resolve(price, ordinal)
        with self.assertRaises(ValueError):
            subject.Market(0, 0, True).book(0, looked_up=True)

    def test_distinguish_orders_from_trajectories(self):
        market = subject.Market(320, 8, True)
        schedules = {market.book(market.resolve(p, i), looked_up=True)[-6:]
                     for p, count in market.bands() for i in range(1, count+1)}
        self.assertEqual(len(schedules), 320)
        early = market.book(0, looked_up=False)
        late = market.book(0, looked_up=True)
        self.assertNotIn(early[-6:], schedules)
        self.assertEqual(early[-6:], late[-6:])
        self.assertEqual(subject.paid(early)+2, subject.paid(late))

    def test_exhaustive_offline_accounting(self):
        output = subject.enumerate_markets()
        self.assertEqual(output["model_calls"], 0)
        self.assertEqual(len(output["cells"]), 26)
        self.assertEqual(output["terminal_traces"], 3650)
        for r in output["cells"]:
            if r["alternatives"]:
                self.assertEqual(r["loss_from_lookup"]+r["loss_from_direct"], 2)
                self.assertEqual(r["optimal_first"] == "lookup", r["changed"])
            else:
                self.assertIsNone(r["uniform_beats_direct"])
