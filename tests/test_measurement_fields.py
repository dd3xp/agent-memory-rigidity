"""Check anonymous count bounds against explicit label assignments."""
import json
from itertools import combinations, product
from pathlib import Path
from unittest import TestCase

from research.paper.measurement_fields import calculate, possible_counts


def assign(rows, count):
    labels = [i for i, size in enumerate(rows) for _ in range(size)]
    results = {}
    for indices in combinations(range(len(labels)), count):
        old = [labels[i] for i in indices]
        joint = sum(label != 3 for label in old)
        reverse = sum(label == 1 and i not in indices for i, label in enumerate(labels))
        results.setdefault(joint, set()).add((old.count(0), reverse))
    return results


class MeasurementFields(TestCase):
    def test_possible_counts_against_assignments(self):
        for rows in product(range(3), repeat=4):
            for count in range(sum(rows) + 1):
                expected = assign(rows, count)
                self.assertEqual(possible_counts(rows, count), set.union(*expected.values()))
                for joint, answers in expected.items():
                    self.assertEqual(possible_counts(rows, count, joint), answers)

    def test_invalid_margins_or_joint_count(self):
        for args in [((1, -1, 1, 0), 1), ((1, 1, 0, 0), 3), ((2, 0, 0, 1), 2, 0)]:
            with self.assertRaises(ValueError):
                possible_counts(*args)

    def test_release(self):
        snapshot = Path(__file__).resolve().parents[1] / "research/paper/measurement-fields.json"
        result = calculate()
        self.assertEqual(result, json.loads(snapshot.read_bytes()))
        audit = result["job_audit"]
        self.assertEqual((audit["practice_jobs"], audit["changed_multi_jobs"]), (64, 96))
        for endpoint in ("low", "high"):
            self.assertEqual(audit["proposals_at_" + endpoint], 10)
            self.assertEqual(audit["delivered_at_" + endpoint], 1)
        totals = result["possible"]["all"]
        self.assertEqual({x for x, y in totals["margins"]}, set(range(14, 19)))
        self.assertEqual(totals["joint_bills"], [[16, 0], [17, 0], [17, 1], [18, 1]])
        self.assertEqual(totals["paired"], [[17, 0]])
        self.assertEqual(result["history_overlap_given_paired_counts"],
                         {"without_history_ids": [6, 17], "observed_histories": 8})
