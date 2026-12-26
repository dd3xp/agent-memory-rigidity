"""Adversarial examples for the two-side direction and actual route checks."""

import unittest
from dataclasses import replace

from research.paper import opposed_workflows as study
from research.paper import record_routes
from research.paper.opposed_sources import Scene, catalog, panels, product, rule


class OutcomeTests(unittest.TestCase):
    def test_protocol_coverage(self):
        self.assertEqual(rule({"matched", "east", "west", "none", "both"}), "opposed_sides")
        self.assertEqual(rule({"matched", "A", "B", "off"}), "opposed_sides")
        self.assertEqual(rule({"matched", "uniform", "mixed", "off"}), "new_third_value")
        with self.assertRaises(ValueError):
            rule({"matched", "west", "none"})

    def test_same_signed_direction_opposite_success_change(self):
        lost = Scene(1, 0, 1, 0, 0, 1, 0)
        saved = replace(lost, off=2)
        for c, effect, observable_loss in ((lost, -1, 1), (saved, 1, 0)):
            answer = study.summarize([c])
            self.assertEqual(answer["direction"], 1)
            self.assertEqual(answer["on_off_success"], observable_loss)
            self.assertEqual(answer["delivery_change"], effect)
            self.assertEqual(answer["stale"], 2)
            self.assertEqual(answer["scenes"], 1)

    def test_two_loss_sources_and_no_missing_drop(self):
        out = study.summarize([Scene(1, 2, 4, 0, None, 3, None)])
        self.assertEqual(out["losses"], 2)
        self.assertEqual(out["direction"], 0)
        self.assertEqual(out["unsubmitted_losses"], 1)
        self.assertEqual(out["both_wrong_losses"], 1)
        self.assertEqual(out["matched_losses"], 1)

    def test_off_gate_preserves_position(self):
        cell = Scene(1, 1, 1, 2, 0, 2, 1)
        groups = {"default": [cell]}
        for v in (28, 40):
            self.assertEqual(study.registered_points(v, groups), [-2])
        for v in (34, 36, 41):
            self.assertEqual(study.registered_points(v, groups), [0])

    def test_directional_recovery_requires_acceptance(self):
        first = Scene(1, 1, 1, 0, 0, 1, 1)
        second = replace(first, west=None, east=0)
        self.assertEqual(study.registered_points(35, {"empty": [first], "full": [second]}), [0, -1])
        self.assertEqual(study.registered_points(35, {"empty": [second], "full": [first]}), [0, 1])

    def test_match_by_scene_not_by_order(self):
        one = Scene(1, 1, 1, None, 0, 1, 2)
        two = replace(one, width=4)
        a, b = replace(one, west=0, off=0), replace(two, west=0, east=0)
        result = study.movements([one, two], [b, a])[-1]
        self.assertEqual(result["old_to_correct_off_gains"], 1)
        self.assertEqual(result["old_to_correct_off_neither"], 2)
        self.assertEqual(result["old_to_correct"], 3)
        with self.assertRaises(ValueError):
            study.match([one, one], [b, a])
        with self.assertRaises(ValueError):
            study.match([two], [one])

    def test_goal_not_arm_name_controls_decoding(self):
        row = dict(published_orders="2", product="west", delivered="False")
        self.assertEqual(product(28, row, 3), 1)
        with self.assertRaises(ValueError):
            product(28, row, 0)

    def test_original_triplet_binds_the_writer(self):
        _, schedule, actual = catalog(35)
        key = next(k for k, x in actual.items() if x["view"] == "east")
        actual[key]["source"] = ""
        with self.assertRaisesRegex(ValueError, "Writer"):
            panels(35, schedule, actual)

    def test_original_six_histograms_match(self):
        outputs = study.products()
        self.assertEqual(len(outputs["coverage.csv"].splitlines()), 18)
        self.assertEqual(len(outputs["outcomes.csv"].splitlines()), 41)


class ExecutedRouteTests(unittest.TestCase):
    def trace(self, wrong, *, method="materialize", reverse=False):
        reads = ["read a/0", "read a/1"]
        if reverse:
            reads.reverse()
        op = record_routes.ORDERS[int(wrong)]
        commands = reads + [f"{method} {op} replay_then_select", "publish", "read never"]
        steps = [dict(action=q.split()[0], cost=k, status=status) for q, k, status in
                 zip(commands, [4, 4, 2, 0], ["read", "read", "materialized", "rejected" if wrong else "published"])]
        row = dict(executed="4", work="10", total="11", catalog="1", target="0",
                   delivered=str(not wrong), published_orders="2" if wrong else "0", source="1")
        path = dict(work=10, path=steps, delivered=not wrong, submitted="east")
        return record_routes.trace(row, {"commands": commands}, path)

    def test_trim_unexecuted_suffix_and_only_drop_order_parameters(self):
        x, y = self.trace(True), self.trace(False)
        self.assertEqual(x.route, y.route)
        self.assertEqual(x.reads, ("a/0", "a/1"))
        self.assertNotEqual(x.route, self.trace(False, method="lookup").route)
        self.assertNotEqual(x.route, self.trace(False, reverse=True).route)

    def test_four_arms_and_failed_references(self):
        a, b = self.trace(True), self.trace(False)
        alt = self.trace(False, reverse=True)
        out = record_routes.summarize([
            ((1, 1, 2), 2, a, b, b, b), ((1, 2, 2), 2, a, b, alt, alt),
            ((2, 2, 2), 2, a, b, a, b), ((1, 1, 2), 1, b, b, b, b)])
        self.assertEqual(out["old_to_correct"], 3)
        self.assertEqual(out["off_both_correct"], 3)
        self.assertEqual(out["four_routes_equal"], 2)
        self.assertEqual(out["unique_comparable_scenes"], 1)
        self.assertEqual(out["four_old_to_correct"], 1)

    def test_missing_routes_do_not_match(self):
        a, b = replace(self.trace(True), route=None), replace(self.trace(False), route=None)
        self.assertEqual(record_routes.summarize([((1, 1, 2), 2, a, b, b, b)])["four_routes_equal"], 0)
