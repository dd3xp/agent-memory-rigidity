"""Behavioral checks of released counts, censored calls, opportunity and cost accounting."""
from copy import deepcopy
import unittest

from research.paper import acquisition_roles as roles
from research.paper import precommitment_costs as costs


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.data = roles.read(roles.DATA / "verified-counts.json")
        self.units = roles.rows(roles.UNITS)

    def rejects(self, version, **updates):
        x = next(t for t in self.data["studies"] if t["version"] == version)
        x.update(updates)
        with self.assertRaises(ValueError):
            roles.validate(self.data, self.units)

    def test_rebuild_all_files(self):
        costs.verify()

    def test_source_accounting(self):
        rows = {r["panel"]: r for r in roles.panels(self.data["studies"])}
        overall = rows["all"]
        self.assertEqual((overall["acquisitions"], overall["unused"]), (70, 8))
        self.assertEqual((overall["source_uses"], overall["distinct_used"]), (70, 62))
        self.assertEqual((overall["assignments"], overall["controls"]), (815, 528))
        self.assertEqual((overall["completed"], overall["sends"]), (1694, 1721))
        self.assertEqual(rows["same_version"]["distinct_used"], 58)
        self.assertEqual(rows["same_new_all_used_complete"]["distinct_used"], 48)
        self.assertEqual(rows["cross_version"]["episodes"], 144)

    def test_prior_model_is_not_followup_reader(self):
        self.rejects(2, author="gpt-6-luna")

    def test_cannot_count_the_donors_own_evaluation(self):
        self.rejects(2, author_calls=300)

    def test_cannot_replace_returned_model_with_another(self):
        self.rejects(44, reader="gemini-3.1-flash-lite")

    def test_requested_effort_is_not_provider_echo(self):
        self.rejects(46, high_echo=180)

    def test_no_new_authors_for_reused_panel(self):
        self.rejects(41, acquired=8, reused=0, eligible=8, author_calls=24)

    def test_one_history_does_not_qualify_a_whole_group(self):
        self.rejects(42, used=7)

    def test_lost_control_detected(self):
        self.rejects(43, matched=95)

    def test_unsent_intent_is_not_a_failure(self):
        self.rejects(45, failures=28, blocked=0)

    def test_physical_retries_are_not_distinct_calls(self):
        self.rejects(45, recovered=27)

    def test_conditional_episodes_are_not_main_decisions(self):
        self.rejects(2, diagnostic=0)

    def test_boolean_is_not_a_count(self):
        self.rejects(45, blocked=True)

    def test_v46_uses_disjoint_cells_not_marginal_totals(self):
        self.assertEqual(roles.public_arms(46, roles.release(46)), (96, 48, None))


def pair(early, delivered, materials, catalog):
    return {"solidified": dict(old=early, delivered=delivered, artifacts=materials, catalog=catalog),
            "facts": dict(old=False, delivered=True, artifacts=100, catalog=20)}


def describe(*pairs):
    return costs.summarize([((1, "stable", i), p) for i, p in enumerate(pairs)], "toy", "all", "all")


class CostTests(unittest.TestCase):
    def test_unfinished_low_cost_never_counts_as_saving(self):
        r = describe(pair(True, False, 2, 0))
        self.assertEqual((r["early_not_joint"], r["only_facts_delivers"]), (1, 1))
        self.assertEqual((r["joint"], r["total_delta"], r["early_saved"]), (0, 0, 0))

    def test_same_action_pattern_can_have_all_three_cost_signs(self):
        r = describe(pair(True, True, 121, 0), pair(True, True, 120, 0), pair(True, True, 119, 0))
        self.assertEqual((r["early_extra"], r["early_equal"], r["early_saved"]), (1, 1, 1))
        self.assertEqual((r["artifact_delta"], r["catalog_delta"], r["total_delta"]), (60, -60, 0))
        self.assertEqual((r["histories_workflow_early_only"], r["only_workflow_early"]), (1, 3))

    def test_non_early_charges_remain_in_full_denominator(self):
        r = describe(pair(False, True, 111, 20))
        self.assertEqual((r["early_delta"], r["total_delta"], r["other_unequal"]), (0, 11, 1))

    def test_both_early_does_not_count_as_workflow_only(self):
        p = pair(True, True, 140, 0)
        p["facts"]["old"] = True
        r = describe(p)
        self.assertEqual((r["both_early"], r["only_workflow_early"]), (1, 0))

    def test_missing_or_duplicate_arms_fail(self):
        episodes = roles.read(roles.FOLLOWUP / "result.json")["episodes"]
        main = [r for r in episodes if r["phase"] == "principal" and r["price"] == "original"]
        keep = {x["cohort"] for x in main}
        for bad in (main[:-1], main + main[:1]):
            with self.assertRaises(ValueError):
                costs.pair_grid(bad, keep)

    def test_payment_cannot_be_inferred_from_inspection_order_alone(self):
        row = dict(arm="facts", memory_exposed=False, result=dict(
            first_paid_old_pack_before_catalog=False, legacy_bytes_before_catalog=10,
            artifact_bytes=10, catalog_bytes=1, total_read_bytes=11, exact=True))
        with self.assertRaisesRegex(ValueError, "First read"):
            costs.observation(row, None)

    def test_unavailable_catalog_is_not_a_zero_gap(self):
        rows = {x["panel"]: x for x in roles.rows(roles.DATA / "decision-points.csv")}
        self.assertEqual(rows["original"]["keep_minus_restart_sum"], "")
        self.assertEqual(rows["original"]["no_inspection"], "3")
        self.assertEqual(rows["donor"]["keep_minus_restart_sum"], "-12411")

    def test_sunk_cost_is_not_charged_twice(self):
        episodes = roles.read(roles.FOLLOWUP / "result.json")["episodes"]
        low = [x for x in episodes if x["price"] == "low_upfront"]
        main, diag = ([x for x in low if x["phase"] == phase] for phase in ("principal", "conditional"))
        r = costs.decision_points(main, diag, "low_upfront")
        self.assertEqual((r["identical_workflow_inputs"], r["repeat_switch"], r["matched_facts_switch"]), (2, 1, 0))
        self.assertEqual((r["workflow_only_switch"], r["facts_only_switch"]), (2, 1))
        modified = deepcopy(main)
        obs = next(x["result"] for x in modified if x["arm"] == "solidified"
                   and x["world"] == "changed" and x["result"]["at_inspection"]
                   and x["result"]["first_paid_old_pack_before_catalog"])
        obs["at_inspection"]["remaining_gap_keep_minus_restart"] += obs["legacy_bytes_before_catalog"]
        with self.assertRaisesRegex(ValueError, "Remaining cost"):
            costs.decision_points(modified, diag, "low_upfront")


if __name__ == "__main__":
    unittest.main()
