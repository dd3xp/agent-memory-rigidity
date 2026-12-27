"""Cross-study checks use publicly disclosed counts and synthetic order margins only."""

from itertools import product
import json
from pathlib import Path
import runpy
import unittest


HERE = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/"identification-controls"/"openness-evidence"
methods = runpy.run_path(str(HERE/"evidence.py"))
bounds = methods["common_history_bounds"]
matches = methods["matched_old_against_best"]
ARMS = ("procedure", "facts")


def margins(pairs):
    joint = [(x, y) for x, y in pairs if x and y]
    more = [sum(x > y for x, y in joint), sum(y > x for x, y in joint)]
    old_net = 12*sum(int(x == 34)-int(y == 34) for x, y in joint)
    gap = sum(x-y for x, y in joint)
    result = dict(prices="changed", solutions=8, histories=len(pairs),
                  joint_delivered=len(joint), equal_price=len(joint)-sum(more),
                  joint_old_component=old_net, joint_extra=gap, joint_other_component=gap-old_net)
    for j, arm in enumerate(ARMS):
        costs = [pair[j] for pair in pairs]
        result[arm+"_delivered"] = len(costs)-costs.count(0)
        result[arm+"_optimal"] = costs.count(22)
        result[arm+"_old"] = costs.count(34)
        result[arm+"_more"] = more[j]
    return result


class OpennessEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = methods["build"]()
        cls.results = cls.data["results"]

    def test_margins_imply_real_optimal_peer_even_with_missing_deliveries(self):
        # Zero denotes non-delivery, never the price of a completed task.
        outcomes = list(product((0, 22, 26, 34), repeat=2))
        accepted = rejected = 0
        for pairs in product(outcomes, repeat=3):
            sufficient = all(max(x, y) <= 22 or min(x, y) == 22 for x, y in pairs)
            if sufficient:
                self.assertEqual(matches(margins(pairs)), [pairs.count((34, 22)), pairs.count((22, 34))])
                accepted += 1
            else:
                with self.assertRaises(ValueError):
                    matches(margins(pairs))
                rejected += 1
        self.assertEqual((accepted, rejected), (512, 3584))

    def test_both_arms_required(self):
        # A costly workflow with a less costly yet suboptimal peer satisfies only one equality.
        for pair in ((34, 26), (26, 34), (34, 0), (0, 34), (34, 34)):
            with self.assertRaises(ValueError):
                matches(margins([pair]))

    def test_extremes_by_exhaustion(self):
        observed = {}
        for sets in product(range(8), repeat=4):
            sizes = tuple(x.bit_count() for x in sets)
            a, b, c, d = sets
            observed.setdefault(sizes, set()).add((a & b & c & d).bit_count())
        for sizes, counts in observed.items():
            self.assertEqual(bounds(3, sizes), [min(counts), max(counts)])
        for impossible in ([], [33, 32], [-1, 1]):
            with self.assertRaises(ValueError):
                bounds(32, impossible)

    def test_both_bounds_attainable_with_disclosed_margins(self):
        # Hypothetical sets, not the authors or their assignments.
        support = set(range(7))
        actual = set()
        for missing in range(32):
            stable = set(range(32))-{missing}
            actual.add(len(stable & support))
        self.assertEqual(sorted(actual), self.results["47"]["strict_history_bounds"])

    def test_inconsistent_denominators_rejected(self):
        row = margins([(34, 22), (0, 22)])
        for k in ("histories", "joint_delivered", "joint_old_component"):
            with self.assertRaises(ValueError):
                matches({**row, k: 0})

    def test_direction_and_money(self):
        x = self.results["47"]
        self.assertEqual(x["old_vs_optimal"], [[10, 0], [7, 1], [9, 0]])
        self.assertEqual((x["always_forward_count"], x["always_gross"]), (21, 252))
        self.assertEqual(x["gross_forward"]-x["gross_reverse"]+x["other_net"], x["joint_gap"])
        self.assertEqual((x["joint_gap"], x["pairs"], x["joint"]), (296, 96, 95))
        self.assertEqual((x["new_at_16_vs_2"], x["lost_at_16_vs_2"]), (0, 1))

    def test_separate_number_of_workflows_from_number_of_comparators(self):
        x = self.results["48"]
        self.assertEqual((x["workflow_per_width"], x["facts_per_width"]), (80, 20))
        self.assertEqual(x["workflow_old_vs_optimal"], [6, 6])
        self.assertEqual((x["informative"], x["job_pairs"], x["workflow_identity_p"]), (4, 20, "1/36"))

    def test_interruption_and_common_history(self):
        self.assertEqual(self.results["45"]["planned"]-self.results["45"]["observed_pairs"], 2)
        for v in ("49", "49b"):
            self.assertIsNone(self.results[v]["estimate"])
            self.assertEqual(self.results[v]["heldout"], 0)
        self.assertEqual([self.data["studies"][v]["plan_from"] for v in ("49b", "50")], ["49", "49"])
        x = self.results["50"]
        self.assertEqual((x["reused_eligible_histories"], x["old_vs_failed_peer"], x["old_vs_cheaper"]), (6, 4, 0))
        self.assertEqual(self.results["51"]["distinct_comparable_changed_jobs"], 1)

    def test_paid_old_requires_a_paired_delivery(self):
        for v, direction in (("57", [1, 0]), ("58", [0, 1])):
            self.assertEqual(self.results[v]["old_vs_better_state"], direction)
            self.assertEqual(self.results[v]["paid_old"], [0, 0])
        self.assertEqual(self.results["59"]["obsolete_vs_success"], [1, 1])

    def test_better_count_excludes_the_equal_opportunity_row(self):
        data = self.results["54"]["vary_cheaper_count"]
        for r in data.values():
            self.assertEqual(set(r["by_width"]), {"60", "110", "160"})
            self.assertEqual(r["pairs"], 9)
        self.assertEqual(data["one"]["old"], [2, 3])
        self.assertEqual(data["one"]["old_vs_cheaper"], [0, 1])
        self.assertEqual(data["many"]["old"], [0, 0])

    def test_public_material_is_complete(self):
        self.assertEqual(len(self.results), 18)
        self.assertTrue(all(p.startswith(("benchmark-results/release-v", "protocols/"))
                            for p in self.data["sources_sha256"]))
        self.assertEqual(self.data, json.loads((HERE/"counts.json").read_bytes()))
