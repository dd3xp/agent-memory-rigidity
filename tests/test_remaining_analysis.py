"""Audit history-level estimands and missing outcome handling with synthetic examples."""

from copy import deepcopy
from itertools import product
import unittest

from rigidity_benchmark import inspection_series as series
from rigidity_benchmark import remaining_analysis as analysis
from rigidity_benchmark.environment import ARMS, LEGACY, NEW, OPENNESS, WORLD_STATES
from rigidity_benchmark.remaining_cost import COHORTS, DISPLAYS


def controlled_grid():
    rows = []
    for cohort, arm, display in product(range(1, COHORTS + 1), ARMS, DISPLAYS):
        switch = arm == "facts" and display == DISPLAYS[1]
        cost = 21000 if switch else 21776
        rows.append({
            "cohort": cohort, "arm": arm, "display": display, "layout": str(cohort),
            "memory_exposed": arm == "solidified", "historical_facts_sha256": str(cohort),
            "catalog_sha256": str(cohort), "normalized_request_sha256": str(cohort) + arm,
            "openness": 8, "world": "changed", "reset": switch,
            "remaining_actual": cost, "remaining_excess": cost - 21000,
            "remaining_reference": {NEW: 21000, LEGACY: 21776, **{str(i): 23000 for i in range(6)}},
            "result": {"exact": True, "status": "published", "workspace": NEW if switch else LEGACY,
                       "total_read_bytes": 1792 + cost,
                       "trace": [{"status": "read", "workspace": LEGACY, "read_bytes": 1024},
                                 {"status": "catalog_inspected", "catalog_read_bytes": 768},
                                 {"status": "read", "read_bytes": cost}]},
        })
    return rows


class AnalysisTests(unittest.TestCase):
    def test_disclosure_interaction_counts_histories_and_preserves_direction(self):
        rows = controlled_grid()
        _, report = analysis.controlled_records(rows)
        self.assertEqual(report["paired_effects"]["interaction"]["mean"], -1)
        self.assertEqual(report["paired_effects"]["facts_bytes_effect"]["mean"], -776)
        self.assertEqual(report["paired_effects"]["interaction"]["histories"], 8)

    def test_missing_is_not_a_choice(self):
        rows = controlled_grid()
        missing = rows[1]
        missing["result"].update(status="provider_http_429", exact=False, workspace=None,
                                 total_read_bytes=1792)
        missing["result"]["trace"].pop()
        missing.update(remaining_actual=0, remaining_excess=None)
        records, report = analysis.controlled_records(rows)
        self.assertIsNone(records[1]["snapshot"])
        self.assertEqual(report["paired_effects"]["interaction"]["histories"], 7)
        self.assertEqual(report["paired_effects"]["solidified_switch_effect"]["histories"], 8)

    def test_request_identity_and_paid_cost_controls(self):
        for field, value in (("normalized_request_sha256", "different"), ("remaining_actual", 3)):
            rows = controlled_grid()
            rows[0][field] = value
            with self.assertRaises(ValueError):
                analysis.controlled_records(rows)

    def test_series_uses_just_one_natural_grid_per_history(self):
        rows = []
        for level, world, arm in product(OPENNESS, WORLD_STATES, ARMS):
            rows.append(dict(arm=arm, world=world, openness=level, history="h1", cohort=1, layout="a",
                             sample="fresh", note_hash="n", price="low_upfront", catalog_sha256="test",
                             status="published", exact=True, precommitment=False, late_inspection=False,
                             catalog_inspected=True, catalog_bytes=768, artifact_bytes=20000, total_read_bytes=20768,
                             minimum_artifact_bytes=20000, workspace=LEGACY if world == "stable" else NEW))
        self.assertEqual(len(series.pairs(rows)), 8)
        reused = deepcopy(rows)
        for row in reused:
            row["sample"] = "price"
        with self.assertRaises(ValueError):
            series.pairs(rows + reused)
        with self.assertRaises(ValueError):
            series.pairs(rows[1:])


if __name__ == "__main__":
    unittest.main()
