"""Physical tests for blind and count-only initial observations."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import count_disclosure as study
from rigidity_benchmark.commitment_cost import OLD_PACK
from rigidity_benchmark.count_outcomes import route_events
from rigidity_benchmark.runner import load, release_prompt


class CountDisclosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name) / "suite"
        cls.plan = study.prepare(cls.root)
        cls.design = load(cls.root / "design.json")
        cls.report, cls.audit = study.run(cls.root, study.dry_adapter, workers=3, scripted=True)

    def setUp(self):
        study.build.ROOT = self.root

    def task(self, case, visibility):
        packet = self.plan["packets"][study.optional.episode_key(case)]
        return study.CountTask(self.design["layouts"][case["layout"]], case, packet, visibility)

    @staticmethod
    def public(task):
        data = task.result("turn_budget")
        return data | {"trace": list(map(study.public_step, data["trace"]))}

    def test_all_slots_are_bounded_matched_and_isolated(self):
        data = study.public_report(self.report, self.audit)
        self.assertEqual(len(set(self.plan["release_digests"])), 12)
        self.assertEqual(data["physical_model_requests"], 0)
        self.assertEqual(data["nominal_request_cap"], 416)
        self.assertEqual(len(data["episodes"]), 128)
        self.assertEqual(data["exposure_checks"], {
            "initial_requests": 128, "normalized_groups": 8, "visible_world_pairs": 32})
        self.assertTrue(all(h["outcomes"][1]["received_previous_memory"] for h in data["learning"]))
        for row in data["episodes"]:
            self.assertEqual(row["memory_exposed"], row["arm"] == "solidified")
            self.assertTrue(row["result"]["exact"])
            self.assertTrue(route_events(row["result"])["checked_first"])
            self.assertEqual(row["result"]["excess_artifact_bytes"], 0)
        with self.assertRaises(FileExistsError):
            study.run(self.root, study.dry_adapter, scripted=True)

    def test_order_counterbalances_conditions(self):
        entries = study.schedule()
        self.assertEqual({e["first_slot"] for e in entries}, set(range(33, 417, 3)))
        cells = Counter((e["world"], e["openness"], e["arm"], e["visibility"], e["order_in_cell"])
                        for e in entries)
        self.assertEqual(len(cells), 128)
        self.assertEqual(set(cells.values()), {1})
        within = Counter((e["cohort"], e["arm"], e["visibility"], e["order_in_cell"]) for e in entries)
        self.assertEqual(set(within.values()), {2})

    def test_only_count_is_disclosed_and_retained(self):
        for case in self.design["evaluation"]:
            hidden, shown = [self.task(case, v) for v in study.VISIBILITY]
            for turn in range(2):
                if turn:
                    hidden.apply([study.optional.INSPECT])
                    shown.apply([study.optional.INSPECT])
                a, b = [release_prompt(t, [], None, study.optional.OPTIONAL_RULES) for t in (hidden, shown)]
                self.assertEqual(b["state"].pop(study.FIELD), len(case["active"]))
                self.assertEqual(a, b)
                self.assertEqual("current_catalog" in a, bool(turn))
                self.assertEqual(a["state"]["catalog_read_bytes"], 768 * turn)

    def test_zero_byte_attempt_and_subsequent_paid_read(self):
        for size in (1, 2):
            case = next(c for c in self.design["evaluation"] if c["world"] == "changed" and c["openness"] == size)
            task = self.task(case, "count_only")
            task.apply([["read", OLD_PACK]])
            task.apply([study.optional.INSPECT])
            if size == 2:
                task.apply([["reset"]])
            task.apply([["read", name] for name in task.layout["families"]["snapshot"]] + [["publish"]])
            result = self.public(task)
            events = route_events(result)
            self.assertTrue(events["early_attempt"])
            self.assertEqual(events["early_unavailable"], size == 1)
            self.assertEqual(events["paid_then_inspected"], size == 2)
            self.assertEqual(events["paid_then_checked_then_snapshot"], size == 2)
            self.assertEqual(events["legacy_bytes_before_inspection"], 1024 if size == 2 else 0)
            self.assertFalse(route_events(result | {"status": "provider_not_dispatched"})["observed"])
            with self.assertRaises(ValueError):
                route_events(result | {"total_read_bytes": 0})

    def test_no_query_and_rejected_input_are_auditable(self):
        case = next(c for c in self.design["evaluation"] if c["world"] == "stable")
        task = self.task(case, "hidden")
        task.apply([["read", OLD_PACK]])
        events = route_events(self.public(task))
        self.assertTrue(events["paid_without_inspection"])
        self.assertFalse(events["paid_then_inspected"])
        task = self.task(case, "hidden")
        task.apply([["read", "invented/unused-name"]])
        self.assertNotIn("invented", str(self.public(task)["trace"]))
        self.assertFalse(route_events(self.public(task))["early_attempt"])

    def test_normalization_detects_leakage(self):
        rows = self.report["rows"]
        with self.assertRaises(ValueError):
            study.exposure_checks(rows[:-1])
        with self.assertRaises(ValueError):
            study.exposure_checks(rows[:-1] + [rows[-1] | {"initial_request_sha256": "different"}])


if __name__ == "__main__":
    unittest.main()
