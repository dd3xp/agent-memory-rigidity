from itertools import product
from unittest import TestCase

from rigidity_benchmark import awm64_design as trial
from rigidity_benchmark.awm64_missing import _bounds, panel_bounds
from rigidity_benchmark.awm64_score import group_summary
from rigidity_benchmark.price44_request import execute_plan


class InterruptedPanelTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = trial.build("2" * 64)["main31"]
        cls.rows = []
        cls.targets = {}
        cls.writers = []
        for n, group in enumerate(cls.groups):
            cells = {}
            for job in group["sequence"]:
                w, changed, arm = job["width"], job["changed"], job["arm"]
                task = trial.h.task(group, item=job)
                idx = (n + w + trial.ARMS.index(arm)) % 5
                use_old = not changed or w == 1 or idx < 2
                choice = trial.h.A if use_old else trial.h.B
                bits = trial.h.display(choice, group["names"])
                action = execute_plan(task, bits, "submitted")
                cls.targets[n, w, changed, arm] = job["slot"]
                cls.rows.append(dict(owner=group["owner"], slot=job["slot"], result=action))
                cells.setdefault((w, changed), {})[arm] = dict(
                    old=use_old, price=action["cost"], delivered=action["delivered"],
                    absent=False, optimal=use_old == (not changed or w == 1))
            cls.writers.append(cells)

    def _report(self, *slots):
        rows = [r for r in self.rows if r["slot"] not in slots]
        return panel_bounds(self.groups, rows, unknown=slots[:1], unopened=slots[1:])["versus_facts"]

    def test_complete_equals_registered_analysis(self):
        signed = group_summary(self.writers)
        for arm, stats in self._report().items():
            ref = signed["changed_multi"]["versus_facts"][arm]
            net = ref["to_old"] - ref["from_old"]
            self.assertEqual(stats["registered_net"], net)
            self.assertEqual(stats["net_bounds"], [net, net])
            counts = signed["wide_minus_two"][arm]["net_by_writer"]
            for sign, count in counts.items():
                self.assertEqual(stats["writer_direction_bounds"][sign], [count, count])

    def test_stable_missing_only_reduces_matched_support(self):
        result = self._report(self.targets[0, 8, False, "awm_lm"])
        for arm, stats in result.items():
            self.assertEqual(stats["complete_pairs"], 96)
            self.assertEqual(stats["coverage"]["8"]["stable_changed_quartets"], 32 - (arm == "awm_lm"))

    def test_missing_shared_fact_limits_all_three_comparisons(self):
        result = self._report(self.targets[1, 2, True, "facts"], self.targets[1, 2, True, "procedure"])
        for arm, stats in result.items():
            self.assertIsNone(stats["registered_net"])
            self.assertEqual(stats["complete_pairs"], 95)
            low, high = stats["net_bounds"]
            self.assertEqual(high - low, 1 + (arm == "procedure"))

    def test_all_missing_and_reject_unaccounted_or_duplicated_slots(self):
        slots = [r["slot"] for r in self.rows]
        result = panel_bounds(self.groups, [], unknown=[], unopened=slots)
        self.assertEqual(result["versus_facts"]["awm_rule"]["net_bounds"], [-96, 96])
        for unknown, unopened in [([], slots[:-1]), (slots[:1], slots), ([], slots[:-1] + ["other"])]:
            with self.assertRaises(ValueError):
                panel_bounds(self.groups, [], unknown=unknown, unopened=unopened)

    def test_terminal_invalid_is_observed_and_wrong_owner_is_rejected(self):
        group = self.groups[0]
        job = next(x for x in group["sequence"] if x["slot"] == self.targets[0, 2, True, "facts"])
        invalid = execute_plan(trial.h.task(group, item=job), None, "invalid")
        rows = [dict(r, result=invalid) if r["slot"] == job["slot"] else r for r in self.rows]
        result = panel_bounds(self.groups, rows, unknown=[], unopened=[])
        self.assertEqual(result["observed"], 1024)
        self.assertEqual(result["versus_facts"]["awm_lm"]["complete_pairs"], 96)
        with self.assertRaises(ValueError):
            wrong = [dict(rows[0], owner=self.groups[1]["owner"]), *rows[1:]]
            panel_bounds(self.groups, wrong, unknown=[], unopened=[])

    def test_every_one_sided_completion(self):
        for f, m in product((0, 1, None), repeat=2):
            possible = [b - a for a, b in product((0, 1), repeat=2)
                        if f in (None, a) and m in (None, b)]
            self.assertEqual(_bounds(f, m), (min(possible), max(possible)))
