"""Cross-check forced-route accounting, endpoint certificates and nonresponse."""
from fractions import Fraction as F
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import forced_accounts as a
from research.paper import forced_delivery as d


# Independent transcription of operating fees and misses from the public tables.
# For interrupted panels the known amounts cover only 95 multi-solution answers.
# Columns: facts, procedure, AWM language-model induction, AWM rule.
ORDER = ("facts", "procedure", "awm_lm", "awm_rule")
TABLE = {
    ("3.1", "stable"): ([(704, 0)] * 4, [(2116, 2), (2120, 0), (2092, 0), (2116, 1)]),
    ("3.1", "changed"): ([(1076, 3)] + [(1088, 0)] * 3,
                         [(2120, 0), (2090, 0), (2118, 1), (2112, 0)]),
    ("3.5", "stable"): ([(702, 1), (704, 0), (708, 1), (704, 0)],
                        [(2114, 0), (2114, 1), (2128, 2), (2132, 2)]),
    ("3.5", "changed"): ([(1086, 1), (1082, 1), (1080, 1), (1084, 1)],
                         [(2132, 2), (2328, 0), (2124, 3), (2118, 4)]),
}


def scenarios(key, method, penalty):
    """Direct loss differences, separating every scored outcome in an unknown cell."""
    single, multi = TABLE[key]
    column = ORDER.index(method)

    def gap(panel):
        return panel[column][0] - panel[0][0] + penalty * (panel[column][1] - panel[0][1])

    extras = [0]
    if key == ("3.1", "stable") and method == "awm_lm":
        extras = list(range(22, 35, 2)) + [penalty] + [s + penalty for s in range(20, 37, 2)]
    if key == ("3.1", "changed") and method == "procedure":
        extras = [22, 34, penalty] + [s + penalty for s in range(20, 37, 2)]
    return [(gap(single), gap(multi) + extra) for extra in extras]


def contrast_holds(arms, penalty, share):
    for key, arm in product(TABLE, arms):
        sign = 1 if key[0] == "3.1" else -1
        for solo, multi in scenarios(key, arm, penalty):
            if sign * (share * solo / 32 + (1 - share) * multi / 96) >= 0:
                return False
    return True


class ForcedDelivery(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = d.calculate()

    def test_release_and_observed_totals(self):
        path = Path(d.__file__).with_name("forced-delivery.json")
        self.assertEqual(self.data, json.loads(path.read_bytes()))
        for (model, price), panels in TABLE.items():
            for block, expected in zip(("single", "multi"), panels, strict=True):
                raw = self.data["ledgers"][model][price][block]
                for name, (cost, missed) in zip(ORDER, expected, strict=True):
                    unknown = model == "3.1" and block == "multi" and (
                        (price, name) in (("changed", "procedure"), ("stable", "awm_lm")))
                    actual = raw["observed"][name]
                    self.assertEqual(actual["observed"], raw["assigned"] - int(unknown))
                    self.assertEqual(actual["observed"] - actual["delivered"], missed)
                    self.assertEqual(actual["paid"], cost)

    def test_signed_partitions(self):
        for model in ("3.1", "3.5"):
            for price, block, method in product(
                    ("stable", "changed"), ("single", "multi"), ORDER[1:]):
                raw = self.data["ledgers"][model][price][block]
                p = raw["paired_vs_facts"][method]
                f, m = (raw["observed"][arm] for arm in ("facts", method))
                unpaired = raw["assigned"] - p["paired"]
                # Both unmatched reference deliveries were optimal at 22.
                self.assertEqual(f["delivered"] - unpaired, p["both"] + p["lost"])
                self.assertEqual(m["delivered"], p["both"] + p["gained"])
                self.assertEqual(m["paid"] - f["paid"] + 22 * unpaired,
                                 p["joint_gap"] + p["one_sided_gap"] + p["rejection_gap"])
                self.assertEqual(p["rejection_gap"], m["failed_bill"] - f["failed_bill"])
                if block == "single":
                    self.assertEqual(p["joint_gap"], 0)

    def test_induction_crosses_without_a_missing_answer(self):
        pair = self.data["ledgers"]["3.1"]["changed"]
        for group, expected in (("single", (32, 29, 0, 102, -90)), ("multi", (96, 95, -4, -22, 24))):
            p = pair[group]["paired_vs_facts"]["awm_lm"]
            self.assertEqual(tuple(p[k] for k in ("paired", "both", "joint_gap", "one_sided_gap",
                                                 "rejection_gap")), expected)
        self.assertEqual(self.data["induction_31_changed"], dict(
            multi_break_even="2", equal_widths_break_even="5", single_share_break_even_at_example="1/9"))

    def test_support_has_separate_no_action_and_rejection(self):
        for key, support in self.data["missing_support"].items():
            self.assertEqual(support["1"], [0] + list(range(20, 37, 2)))
            self.assertEqual(support["0"], [22, 34] if key == "2-changed" else list(range(22, 35, 2)))

    def test_every_extremum(self):
        for key, method in product(TABLE, ORDER[1:]):
            output = self.data["gaps_vs_facts"][key[0]][key[1]]
            for x in (0, 2, 5, 9, 14, 20, 22, 96, 120):
                values = scenarios(key, method, x)
                for name, costs in (("single", [s for s, m in values]),
                                    ("multi", [m for s, m in values]),
                                    ("all", [s + m for s, m in values])):
                    terms = output[name]["worst_gap_max_of"][method]
                    self.assertEqual(max(v["bill"] + x * v["unfilled"] for v in terms), max(costs))
                    if x == 20:
                        self.assertEqual(output[name]["example_gap"][method], [min(costs), max(costs)])

    def test_exact_reversal_boundaries(self):
        for key, arms, cutoff in (("procedure_reversal", ["procedure"], 9),
                                  ("all_three_reversal", ORDER[1:], 14)):
            r = self.data[key]
            self.assertEqual(r["penalty_at_equal_widths"], [str(cutoff), "96"])
            self.assertEqual(r["single_share_at_example"], ["13/85", "10/37"])
            for i in range(205):
                x = F(i, 2)
                self.assertEqual(contrast_holds(arms, x, F(1, 4)), cutoff < x < 96)
            for x in [F(i, 100) for i in range(101)] + [F(13, 85), F(10, 37)]:
                self.assertEqual(contrast_holds(arms, 20, x), F(13, 85) < x < F(10, 37))

    def test_ambiguous_one_sided_charge_refused(self):
        self.assertEqual(a.charge_outside_joint(22, 31, 30, 30, 664), 22)
        with self.assertRaises(ValueError):
            a.charge_outside_joint(22, 31, 30, 30, 660)
        with self.assertRaises(ValueError):
            a.charge_outside_joint(22, 31, 31, 30, 662)

    def test_public_mismatch_refused(self):
        data = json.loads((a.SOURCE / "three-window-aggregates.json").read_bytes())
        paper = json.loads((a.SOURCE / "three-window-tables.json").read_bytes())
        paper["methods"]["procedure"]["bills"]["n"] += 1
        with self.assertRaises(ValueError):
            a.three_periods(data, paper)
