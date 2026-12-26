from unittest import TestCase

from research.paper import initial_attempts as first
from research.paper.acquisition_roles import DATA, rows


class FirstActionTests(TestCase):
    def test_release_matches(self):
        for name, content in first.products().items():
            self.assertEqual((DATA / name).read_bytes(), content)

    def test_rejection_cost_without_byte_charge(self):
        grid = rows(DATA / "first-actions.csv")
        record, = (x for x in grid if x["panel"] == "donor_all" and x["world"] == "changed"
                   and x["routes"] == "1" and x["price"] == "all")
        self.assertEqual((record["pairs"], record["note_only_old"], record["note_paid"]), ("8", "4", "0"))
        self.assertEqual((record["blocked_and_recovered"], record["blocked_one_extra_equal_bytes"]), ("4", "4"))
        self.assertEqual((record["blocked_delta_decisions"], record["blocked_delta_bytes"]), ("4", "0"))

    def test_later_unavailable_read_is_not_a_rejected_start(self):
        row = dict(cohort=1, world="changed", openness=1, arm="facts", decisions=2, result=dict(
            inspection_before_artifact_attempt=True, legacy_unavailable_attempted=True,
            first_workspace_attempted="wide", first_paid_old_pack_before_catalog=False,
            total_read_bytes=900, exact=True))
        self.assertEqual(first.classify(row).action, "catalog")

    def test_no_turn_is_not_inspection(self):
        row = dict(cohort=1, world="changed", openness=1, arm="facts", decisions=1, result=dict(
            inspection_before_artifact_attempt=False, first_workspace_attempted="",
            first_paid_old_pack_before_catalog=False, status="invalid_response", total_read_bytes=0,
            exact=False))
        self.assertEqual(first.classify(row).action, "invalid")
        row["result"]["status"] = "other"
        with self.assertRaises(ValueError):
            first.classify(row)

    def test_count_pairs_only_within_identical_first_request(self):
        old = first.Opening("legacy", True, True, 2, 200)
        inspect = first.Opening("catalog", False, True, 2, 200)
        invalid = first.Opening("invalid", False, False, 1, 0)
        items = [((h,), {"facts": event}) for h, event in
                 [(1, old), (1, inspect), (1, inspect), (1, invalid), (2, old), (2, old)]]
        r = first.consistency(items, "donor_all", "facts")
        self.assertEqual((r["invalid"], r["mixed_groups"]), (1, 1))
        self.assertEqual((r["discordant_pairs"], r["comparable_within_input_pairs"]), (2, 4))

    def test_leave_one_history_counts_grouped_choices(self):
        old = first.Opening("legacy", True, True, 2, 200)
        inspect = first.Opening("catalog", False, True, 2, 200)
        items = [((h,), {"solidified": a, "facts": b}) for h, a, b in
                 [(1, old, inspect), (1, old, inspect), (2, inspect, old)]]
        r = first.compare(items, "toy", "all", "all", "all")
        self.assertEqual((r["positive"], r["negative"]), (1, 1))
        self.assertEqual((r["leave_one_min"], r["leave_one_max"]), (-1, 2))
