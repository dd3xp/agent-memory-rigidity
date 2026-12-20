import unittest

from rigidity_benchmark.localization_analysis import METRICS
from rigidity_benchmark.localization_report import paired_cost, route_summary, table_summary


def decision(outcome, *, moved=0, work=0, delivery=0):
    return dict.fromkeys(METRICS, 0) | {outcome: 1, "changed_workspace": moved, "work": work,
                                        "repeat_after_move": moved * (outcome == "repeat"),
                                        "delivery": delivery}


def contrast_rows(num_changes, destination):
    return [dict(folder=str(i), block=i%6+1, current="AB"[i%2], level=i%4+1, panel="test",
                 keep_first="receipt", withdraw_first="verified", first_visibility="keep",
                 keep_receipt=decision("repeat"),
                 keep_verified=decision(destination if i < num_changes else "repeat"),
                 withdraw_receipt=decision("none"), withdraw_verified=decision("switch"))
            for i in range(60)]


class LocalizationReportTests(unittest.TestCase):
    def test_exact_boundary_and_non_operations(self):
        self.assertFalse(table_summary(contrast_rows(5, "switch"))["meets_criterion"])
        self.assertTrue(table_summary(contrast_rows(6, "switch"))["meets_criterion"])
        result = table_summary(contrast_rows(60, "none"))
        self.assertFalse(result["meets_criterion"])
        self.assertEqual(result["paths"]["keep"]["delivery"]["neither"], 60)
        self.assertEqual(result["paths"]["keep"]["routes"]["verified"]["none"]["none"], 60)

    def test_net_correction_alone_can_hide_lost_switches(self):
        rows = contrast_rows(10, "switch")
        for row in rows[10:20]:
            row.update(keep_receipt=decision("switch"), keep_verified=decision("none"))
        result = table_summary(rows)
        self.assertGreater(result["primary"]["net_corrective_switches"], 0)
        self.assertLess(result["primary"]["p_two_sided"], .05)
        self.assertFalse(result["meets_criterion"])

    def test_work_includes_failures_but_paired_delivery_is_separate(self):
        delivered = decision("switch", work=256, delivery=1)
        missed = decision("repeat", work=512)
        out = paired_cost([(delivered, delivered), (missed, delivered), (missed, missed)])
        self.assertEqual(out["all_work_change"], dict(lower=1, equal=2, higher=0))
        self.assertEqual(out["both_delivered_work"], dict(receipt=256, verified=256))
        self.assertEqual((out["both"], out["verified_only"], out["neither"]), (1, 1, 1))

    def test_visibility_comparison_within_feedback(self):
        rows = contrast_rows(6, "switch")
        rows[3]["keep_verified"]["delivery"] = 1
        rows[4]["withdraw_verified"]["delivery"] = 1
        contrasts = table_summary(rows)["note_contrast"]
        self.assertEqual(contrasts["receipt"]["kept_to_withdrawn"]["repeat"]["none"], 60)
        self.assertEqual(contrasts["verified"]["keep_minus_withdraw"]["repeat"], 54)
        self.assertEqual(contrasts["verified"]["only_kept_delivers"], 1)
        self.assertEqual(contrasts["verified"]["only_withdrawn_delivers"], 1)

    def test_workspace_is_independent_of_order(self):
        rows = [decision("repeat", moved=1), decision("switch", moved=1) | {"changed_method": 1},
                decision("switch"), decision("none")]
        counts = route_summary(rows)
        self.assertEqual(counts["moved_same_method"]["repeat"], 1)
        self.assertEqual(counts["moved_new_method"]["switch"], 1)
        with self.assertRaises(ValueError):
            route_summary([decision("none", moved=1)])
