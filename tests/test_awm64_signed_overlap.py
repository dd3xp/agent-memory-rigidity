"""Synthetic writers only. No live replies or local experiment directories."""

from itertools import product
from unittest import TestCase

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_signed_overlap import (
    DIRECTIONS, PAIRS, WIDTHS, _describe, _options, _ranges, _rate, _sign, signed_overlap,
)
from rigidity_benchmark.awm64_window_public import public_summary
from rigidity_benchmark.price44_request import execute_plan
from tests.test_awm64_window_public import inputs, toy


def vary(changes):
    groups, histories, windows = toy()
    writers = {g["owner"]: i for i, g in enumerate(groups)}
    rows = {r["slot"]: r for block, _ in windows for r in block}
    updated = 0
    for g, item in schedule(groups):
        k = writers[g["owner"]], item["width"], item["changed"], item["arm"]
        if k not in changes:
            continue
        choice = changes[k]
        job = design.task(g, item=item)
        if choice == "other":
            bits = next(b for b, price in design.feasible(job).items() if 22 < price < 34)
        elif choice == "miss":
            bits = "0000000"
        elif choice is None:
            bits = None
        else:
            bits = design.display(choice, g["names"])
        rows[item["slot"]]["result"] = execute_plan(job, bits, "invalid" if bits is None else "submitted")
        updated += 1
    assert updated == len(changes)
    return groups, histories, windows


def release(data):
    return signed_overlap(*data, public_summary(*inputs(data)))["methods"]


class OverlapTest(TestCase):
    def test_crossing_even_when_the_margins_do_not_move(self):
        a = _describe([(1, 1, -1), (-1, 0, 1)])
        b = _describe([(1, 1, 1), (-1, 0, -1)])
        self.assertEqual(a["widths"], b["widths"])
        pair = a["pairs"]["2-16"]
        self.assertEqual((pair["harm_to_benefit"], pair["benefit_to_harm"]), (1, 1))
        self.assertEqual(pair["harm"]["repeat"], 0)
        self.assertEqual(pair["harm"]["common_change"], 0)
        self.assertEqual(b["pairs"]["2-16"]["harm"]["repeat"], 1)
        self.assertEqual(a["writers"]["both_directions"], 2)

    def test_marginal_growth_entirely_compositional(self):
        a = _describe([(1, 0, 1), (None, None, 1)])
        step = a["pairs"]["2-16"]["harm"]
        self.assertEqual((step["common_change"], step["unmatched_right"], step["total_change"]), (0, 1, 1))
        self.assertEqual(a["writers"]["comparable"], 1)
        self.assertEqual(a["writers"]["harm"]["repeat_events"], 2)
        self.assertEqual(a["writers"]["harm"]["events"], 3)

    def test_all_pairs_of_signed_histories(self):
        examples = list(product((None, 0, -1, 1), repeat=3))
        count = 0
        for rows in product(examples, repeat=2):
            got = _describe(rows)
            known = [{i for i, r in enumerate(rows) if r[k] is not None} for k in range(3)]
            for key, value in DIRECTIONS.items():
                a, b, c = flags = [{i for i, r in enumerate(rows) if r[k] == value} for k in range(3)]
                self.assertEqual(got["writers"][key]["repeat"], len((a & b) | (a & c) | (b & c)))
                for i, j in PAIRS:
                    pair = got["pairs"][f"{WIDTHS[i]}-{WIDTHS[j]}"]
                    self.assertEqual(pair["common"], len(known[i] & known[j]))
                    left, right = flags[i], flags[j]
                    s = pair[key]
                    self.assertEqual((s["repeat"], s["left_only"], s["right_only"]),
                                     (len(left & right), len((left-right) & known[j]), len((right-left) & known[i])))
                    self.assertEqual((s["unmatched_left"], s["unmatched_right"]),
                                     (len(left-known[j]), len(right-known[i])))
            count += 1
        self.assertEqual(count, 4096)

    def test_denominators_travel_with_numerators(self):
        variants = [_describe([(1, 1, None), (x, 1, None)]) for x in (None, 0, 1)]
        a = _ranges(variants)["harm"]
        self.assertEqual(a["repeat"], [1, 2])
        self.assertEqual(a["repeat_rate"], dict(low=[1, 2], high=[2, 2], zero_denominator_possible=False))
        self.assertEqual(a["2-16"]["recurrence"], dict(low=None, high=None, zero_denominator_possible=True))
        self.assertEqual(_rate([(0, 0), (0, 1)]), dict(low=[0, 1], high=[0, 1], zero_denominator_possible=True))

    def test_gap_cannot_change_into_an_impossible_direction(self):
        labels = ("miss", "old", "alternative", "other")
        for f, old, prior in product(labels[:3], labels[:3], labels[:3]):
            cells = {(True, "facts"): (f,), (True, "procedure"): None,
                     (False, "facts"): (old,), (False, "procedure"): (prior,)}
            feasible = {None, _sign(f, "old"), _sign(f, "alternative")}
            self.assertEqual(set(_options(cells, "procedure", False)), feasible)
            self.assertEqual(set(_options(cells, "procedure", True)),
                             feasible if old == prior == "old" else {None})
        for f, m, old in product(labels, repeat=3):
            cells = {(True, "facts"): (f,), (True, "awm_lm"): (m,),
                     (False, "facts"): (old,), (False, "awm_lm"): None}
            self.assertEqual(_options(cells, "awm_lm", False), (_sign(f, m),))
            self.assertEqual(set(_options(cells, "awm_lm", True)),
                             {None, _sign(f, m)} if old == "old" else {None})


class SyntheticThreePeriodTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = public_summary(*inputs(toy()))
        cls.full = signed_overlap(*toy(), cls.main)["methods"]

    def test_two_distinct_holes_and_unchanged_price_restriction(self):
        p, lm = self.full["procedure"], self.full["awm_lm"]
        self.assertEqual(p["excluded"]["2"]["missing_changed"], 1)
        self.assertEqual(p["repriced"]["pairs"]["2-16"]["common"], 31)
        self.assertEqual(p["repriced"]["bounds"]["harm"]["2-16"]["common_change"], [0, 1])
        self.assertEqual(lm["excluded"]["16"]["incomplete_four"], 1)
        self.assertEqual(lm["repriced"]["writers"]["complete"], 32)
        self.assertEqual(lm["stable_best"]["writers"]["complete"], 31)
        self.assertEqual(lm["stable_best"]["bounds"]["harm"]["2-16"]["recurrence"]["low"], [31, 31])
        self.assertEqual(lm["repriced"]["writers"]["harm"]["repeat_events"], 96)
        self.assertEqual(self.full["awm_rule"]["stable_best"]["writers"]["complete"], 32)

    def test_bidirectional_switch_paid_and_unpaid_misses_and_intermediate_price(self):
        result = release(vary({
            (12, 8, True, "facts"): design.A, (12, 8, True, "procedure"): design.B,
            (13, 8, True, "procedure"): "miss", (14, 8, True, "facts"): None,
            (15, 8, True, "facts"): "other", (16, 8, False, "procedure"): design.B,
        }))["procedure"]
        plain, strict = result["repriced"], result["stable_best"]
        self.assertEqual(plain["widths"]["8"], dict(eligible=30, harm=28, benefit=1, other=1))
        self.assertEqual(strict["widths"]["8"], dict(eligible=29, harm=27, benefit=1, other=1))
        self.assertEqual(result["excluded"]["8"], dict(missing_changed=0, changed_miss=2,
                                                      incomplete_four=0, outside=1, miss=2))
        self.assertEqual(strict["pairs"]["2-8"]["harm_to_benefit"], 1)
        self.assertEqual(strict["pairs"]["8-16"]["benefit_to_harm"], 1)
        self.assertEqual(strict["pairs"]["8-16"]["harm"]["unmatched_right"], 3)

    def test_zero_comparability_does_not_mean_zero_risk(self):
        result = release(vary({(i, w, True, "facts"): None for i in range(32) for w in WIDTHS}))
        for key in result.values():
            self.assertEqual(key["repriced"]["writers"]["comparable"], 0)
            self.assertIsNone(key["repriced"]["bounds"]["harm"]["repeat_rate"]["low"])

    def test_refuses_other_aggregate_or_unclosed_window(self):
        data = vary({(9, 8, True, "procedure"): design.B})
        with self.assertRaises(ValueError):
            signed_overlap(*data, self.main)
        data[2][-1][0].pop()
        with self.assertRaises(ValueError):
            signed_overlap(*data, self.main)

    def test_only_fixed_aggregate_keys_survive(self):
        def check_fields(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    self.assertNotIn(k, ("owner", "slot", "notes", "streams", "result", "prices"))
                    check_fields(v)
            elif isinstance(obj, list):
                self.assertEqual(len(obj), 2)
                self.assertTrue(all(type(n) is int for n in obj))
            else:
                self.assertTrue(obj is None or type(obj) in (bool, int))

        check_fields(self.full)
