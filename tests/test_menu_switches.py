import json
from fractions import Fraction
import unittest

from research.paper import menu_sensitivity as power
from rigidity_benchmark import menu_switches as menus
from rigidity_benchmark.equivalent_quotes import twins
from rigidity_benchmark.price46_design import ORDERS, feasible


class MenuSwitches(unittest.TestCase):
    def setUp(self):
        self.bank = json.loads(menus.CERTIFICATE.read_bytes())["blocks"]
        self.amounts = self.bank[0]["amounts"]

    def test_fresh_generation_and_full_enumeration(self):
        result = menus.certificate()
        self.assertEqual(json.loads(menus.CERTIFICATE.read_bytes()), result)
        self.assertEqual(result["checked"]["held_out_boards"], 12 * 2 * 10 * 4)
        self.assertEqual(result["checked"]["training_boards"], 12 * 2 * 2 * 2)
        self.assertEqual(len({tuple(sorted(b["amounts"][:3])) for b in self.bank}), 12)

    def test_switch_only_adds_targeted_plan(self):
        for enabled in menus.FACES:
            before = menus.volumes(enabled)
            fees = feasible(menus.ledger(self.amounts, before, 1))
            self.assertEqual(set(fees.values()), {34, *enabled})
            for v in sorted(set(menus.OPTION) - set(enabled)):
                after = menus.volumes(sorted((*enabled, v)))
                new = feasible(menus.ledger(self.amounts, after, 1))
                self.assertEqual(new, {**fees, menus.OPTION[v]: v})
                self.assertEqual(sorted(after), sorted(before))
                edited = tuple(i for i in range(7) if before[i] != after[i])
                self.assertEqual(edited, menus.SWAPS[v])

    def test_same_digits_for_menu_and_sham_edits(self):
        def diff(first, second):
            return sorted(x for x, y in zip(first, second, strict=True) if x != y)

        for price_set in menus.SHAMS:
            base = menus.volumes(price_set)
            sham = menus.volumes(price_set, sham=True)
            self.assertEqual(diff(base, sham), [1, 6])
            self.assertEqual(feasible(menus.ledger(self.amounts, base, 2)),
                             feasible(menus.ledger(self.amounts, sham, 2)))
        for placebo in (True, False):
            self.assertEqual(diff(*(menus.volumes(m, placebo) for m in menus.SHAMS)), [1, 6])
        with self.assertRaises(ValueError):
            menus.volumes((22, 30), True)

    def test_reversing_prices_swaps_columns_even_after_rendering(self):
        for mirror in (False, True):
            for current, previous in zip(
                twins(menus.ledger(self.amounts, menus.VOLUME, 4, mirror, False)),
                twins(menus.ledger(self.amounts, menus.VOLUME, 4, mirror, True)), strict=True
            ):
                for a, b in zip(current["streams"], previous["streams"], strict=True):
                    self.assertEqual([a["prices"][k] for k in ORDERS],
                                     [b["prices"][k] for k in reversed(ORDERS)])

    def test_reject_duplicate_and_bad_training_cost(self):
        self.bank[0]["old"][0] = self.bank[1]["old"][1]
        with self.assertRaises(ValueError):
            menus.audit(self.bank)
        paper = self.bank[0]["old"][1]
        spec = menus.ledger(paper["amounts"], paper["volumes"], 4, old_cheap=True)
        with self.assertRaises(ValueError):
            menus._check_board(spec, {menus.ORDINARY: 34}, False)

    def test_reject_off_center_even_when_accepted(self):
        spec = menus.ledger(self.amounts, menus.VOLUME, 4)
        spec["center"] = 15
        with self.assertRaisesRegex(ValueError, "margin"):
            menus._check_board(spec, feasible(spec), False)


class SignSensitivity(unittest.TestCase):
    def test_exact_size_and_power(self):
        self.assertEqual(power.sign_p(5, 5), Fraction(1, 16))
        self.assertEqual(power.sign_p(6, 6), Fraction(1, 32))
        self.assertGreater(power.sign_p(12, 9), Fraction(1, 20))
        self.assertLess(power.sign_p(12, 10), Fraction(1, 20))
        self.assertEqual(power.sensitivity(12, 1, "1/2"), Fraction(158, 4096))
        self.assertEqual(power.sensitivity(6, "1/2", 1), Fraction(1, 64))
        self.assertEqual(power.sensitivity(12, 0, 1), 0)
        self.assertEqual(power.OUTPUT.read_text(encoding="utf8"), power.table())

    def test_probabilities_cannot_exceed_one(self):
        with self.assertRaises(ValueError):
            power.sensitivity(12, 1, "6/5")
        with self.assertRaises(ValueError):
            power.sign_p(2, 3)


if __name__ == "__main__":
    unittest.main()
