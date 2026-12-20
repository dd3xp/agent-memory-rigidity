"""No trial result is needed to test the next proposed contrast."""
from copy import deepcopy
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.bank_exposure import HIDDEN, compare, controls, expose, flows, scenario, sensitivity
from rigidity_benchmark.common34_design import plan
from rigidity_benchmark.selective_graph import ORDER


class Exposure(TestCase):
    def setUp(self):
        episode = dict(events=[dict(status="read", action=["read", "w0/0"]),
                               dict(status="materialized", action=["materialize", *ORDER]),
                               dict(status="materialized", action=["advance", *reversed(ORDER)]),
                               dict(status="published", action=["publish"])])
        self.bank = [deepcopy(episode) for _ in range(8)]

    def test_only_historical_operands(self):
        saved = deepcopy(self.bank)
        self.assertEqual(expose(self.bank, "empty"), [])
        self.assertEqual(expose(self.bank, "full"), self.bank)
        masked = expose(self.bank, "masked")
        self.assertEqual(len(canonical(masked)), len(canonical(self.bank)))
        self.assertEqual(self.bank, saved)
        self.assertEqual(canonical(masked).count(HIDDEN.encode()), 32)
        self.assertEqual(masked[3]["events"][1]["action"][0], "materialize")
        self.assertEqual(masked[3]["events"][0], saved[3]["events"][0])

    def test_unplanned_literal_is_rejected(self):
        self.bank[0]["other"] = ORDER[0]
        with self.assertRaises(ValueError):
            expose(self.bank, "masked")

    def test_validate_mode(self):
        for mode in ("full", "masked", "empty", "other"):
            with self.assertRaises(ValueError):
                expose(self.bank[:7], mode)

    def test_six_complete_balanced_choices(self):
        groups = controls(plan())["schedules"]
        self.assertEqual(len(groups), 6)
        self.assertEqual({x["slots"] for x in groups}, {192})

    def test_source_independent_rule_cancels(self):
        for name in ("nothing_executed", "always_correct", "east_bias", "symmetric_mistake"):
            self.assertEqual(compare(scenario(name), "empty")["net"], 0)

    def test_absent_submissions_never_count_as_recovery(self):
        a = flows(scenario("blocked_with_bank"), "empty")
        self.assertEqual(a["test"]["ungated_numerator"], 32)
        self.assertEqual(a["test"]["net"], 0)
        self.assertEqual(a["flows"]["old_to_no_product"], 32)
        self.assertFalse(a["supports_recovery"])

    def test_opposite_errors_do_not_count_as_repaired(self):
        a = flows(scenario("induced_opposite"), "empty")
        self.assertEqual(a["test"]["net"], 32)
        self.assertEqual(a["net_own_gain"], 0)
        self.assertFalse(a["supports_recovery"])

    def test_mask_separates_policy_predictions(self):
        for name, diff in (("only_full_helps", 32), ("any_bank_helps", 0)):
            cells = scenario(name)
            self.assertEqual(compare(cells, "empty")["net"], 32)
            self.assertEqual(compare(cells, "masked")["net"], diff)
            self.assertTrue(flows(cells, "empty")["supports_recovery"])

    def test_swap_antisymmetry(self):
        forward = compare(scenario("only_full_helps"), "empty")
        backward = compare(scenario("opposite"), "empty")
        self.assertEqual(forward["net"], -backward["net"])
        self.assertEqual(forward["two_sided_p"], backward["two_sided_p"])
        self.assertEqual(forward["two_sided_p"], 2/2**32)
        self.assertEqual(forward["difference_per_position"], 1)

    def test_no_repeated_positions_or_missing_views(self):
        cells = scenario("always_correct")
        cells[-1] = cells[0]
        with self.assertRaises(ValueError):
            compare(cells, "empty")
        with self.assertRaises(ValueError):
            compare(cells[:-1], "empty")

    def test_no_power_if_too_few_switches(self):
        self.assertEqual(sensitivity(5, 1), 0)
        self.assertEqual(sensitivity(6, 1), 1)
        self.assertEqual(sensitivity(6, .5), 1/64)
