"""Public projection and counting checks. No stored decisions or API calls."""
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import unittest

from research.paper import cross_round as cr
from rigidity_benchmark.awm64_memory import StudyRequest
from rigidity_benchmark.awm64_trial import heldout
from rigidity_benchmark.price44_request import remember, submit


class Schedule(unittest.TestCase):
    def test_design_and_order(self):
        data = cr.design_check()
        self.assertEqual((data["sheets"], data["practices"], data["held_out"]), (32, 64, 256))
        self.assertEqual(data["order_histogram_sorted"], [1, 4, 5, 7, 7, 8])
        self.assertEqual(data["arms"], [2, 4])

    def test_same_material_and_synthetic_feedback(self):
        # Only exercise the two serializers. Use mock history and a fixed note.
        group = cr.design.replica()["schedule"][0]
        model = cr.design.MODELS["main35"]
        fake = [dict(delivered=True, cost=22, totals=dict(amount=123, volume=44))] * 2
        notes = {cr.F: None, cr.P: "synthetic"}
        history = dict(old=fake, notes=notes)
        for arm, note in notes.items():
            row = dict(width=2, changed=True, arm=arm, slot="offline")
            first = submit("offline", cr.jobs.task(group, item=row), note=note)
            first.content["historical_facts"] = [
                dict(job=cr.jobs.task(group, old=i), accepted=r["delivered"],
                     cost=r["cost"], totals=r["totals"]) for i, r in enumerate(fake)]
            second, _ = heldout(group, history, row, model)
            self.assertTrue(first.wire_bytes() == second.wire_bytes())
        for req in (submit("offline", cr.jobs.task(group, old=0)), remember("offline", fake)):
            other = StudyRequest("offline", model, req.content)
            self.assertTrue(req.wire_bytes() == other.wire_bytes())

    def test_reject_split_job_or_missing_condition(self):
        seq = [dict(r) for r in cr.design.replica()["schedule"][0]["sequence"]]
        for k, v in (("changed", not seq[0]["changed"]), ("arm", seq[0]["arm"])):
            with self.assertRaises(ValueError):
                cr.job_order([seq[0], dict(seq[1], **{k: v}), *seq[2:]], (cr.P, cr.F))


class Coupling(unittest.TestCase):
    def test_small_tables_against_label_permutations(self):
        for a, b in [([0, 7, 7, 4], [2, 0, 1, 1]), ([5] * 3, [1, 4, 7]),
                     ([7], [7]), ([0, 0, 5, 7, 7], [0, 0, 2, 2, 7])]:
            expected = {frozenset(Counter(zip(a, seq, strict=True)).items())
                        for seq in permutations(b)}
            actual = [frozenset(((x, y), n) for x, y, n in t)
                      for t in cr.pairings(Counter(a), Counter(b))]
            self.assertEqual(set(actual), expected)
            self.assertEqual(len(actual), len(expected))

    def test_inconsistent_frequencies(self):
        for bad in [{}, {7: 2}, {8: 1}, {1: 2, 2: -1}, {1: 1.0}]:
            with self.assertRaises(ValueError):
                list(cr.pairings({0: 1}, bad))

    def test_hamming_and_overlap(self):
        p = cr.profile(((7, 2, 2), (0, 1, 3), (5, 5, 1)))
        self.assertEqual([p[k] for k in ("changed_sheets", "changed_jobs", "retained_jobs",
                                         "new_jobs", "lost_jobs", "lost_both_ends")],
                         [5, 7, 4, 3, 4, 2])

    def test_joint_extremes_and_accounting(self):
        _, _, a, b = cr.inputs()
        self.assertEqual(a, {0: 22, 4: 1, 5: 2, 7: 7})
        self.assertEqual(b, {0: 24, 1: 1, 2: 2, 5: 1, 7: 4})
        values = []
        for table in cr.pairings(a, b):
            p = cr.profile(table)
            self.assertEqual(p["changed_jobs"], 9 + 2 * p["new_jobs"])
            self.assertEqual(p["retained_jobs"] + p["new_jobs"], 17)
            self.assertEqual(p["lost_jobs"] + p["retained_jobs"], 26)
            values.append((p["changed_sheets"], p["changed_jobs"], p["shared_triples"]))
        self.assertEqual(len(values), 1250)
        self.assertIn((5, 9, 4), values)
        self.assertIn((18, 43, 0), values)
        self.assertIn((11, 23, 0), values)


class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = cr.calculate()

    def test_overlap_frontier(self):
        r = self.result["coupling"]
        self.assertEqual(r["ranges"]["lost_both_ends"], [3, 9])
        self.assertEqual(r["ranges"]["shared_multi"], [0, 5])
        self.assertEqual(r["no_new_jobs"]["triple_to_mid_only"], [2, 2])
        self.assertEqual([r["lower_by_shared_triples"][str(i)]["new_jobs"]
                          for i in range(5)], [7, 4, 2, 1, 0])

    def test_minimum_action_changes(self):
        r = self.result["controls"]
        self.assertEqual(r["min_procedure_A_to_B_facts_B"], [3, 0, 3])
        self.assertEqual(r["min_sheets_flipped_both_ends_facts_B"], 1)
        self.assertEqual(r["min_also_both_practices"], [1, 0, 1])
        self.assertEqual(r["min_also_both_practices_and_both_stable_A"], [1, 0, 0])

    def test_retest_separated(self):
        r = self.result["two_solution_retest"]
        self.assertEqual(r["harm_v47_v64_v65"], [10, 5, 11])
        self.assertEqual((r["persisted"], r["new_from_both_B"], r["new_from_both_A"]), (5, 5, 1))

    def test_control_requires_complete_procedure_coverage(self):
        a, b, x, y = cr.inputs()
        b["scientific"]["assigned"]["cells"]["2-changed"]["totals"][cr.P]["delivered"] -= 1
        with self.assertRaises(ValueError):
            cr.controls(a, b, x, y, self.result["coupling"]["ranges"])

    def test_snapshot(self):
        path = Path(cr.__file__).with_name("cross-round.json")
        self.assertEqual(self.result, json.loads(path.read_bytes()))
