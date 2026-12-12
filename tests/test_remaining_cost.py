"""Verify both visibility conditions using the real physical tools, without models."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import remaining_cost as study
from rigidity_benchmark.environment import LEGACY, NEW
from rigidity_benchmark.runner import load, release_prompt


class RemainingCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name) / "suite"
        cls.plan = study.prepare(cls.root)
        cls.design = load(cls.root / "design.json")
        cls.report, cls.audit = study.run(cls.root, study.dry_adapter, workers=2, scripted=True)

    def test_full_grid_is_disjoint_and_replay_safe(self):
        self.assertEqual(len(set(self.plan["release_digests"])), 24)
        self.assertEqual(self.report["physical_model_requests"], 0)
        self.assertEqual(self.report["nominal_request_cap"], 480)
        self.assertEqual(len(self.report["paired"]), 64)
        self.assertEqual(self.report["exposure_checks"]["natural_identical_groups"], 16)
        self.assertEqual(len(self.report["controlled"]), 32)
        self.assertTrue(all(row["result"]["exact"] for row in self.report["rows"]))
        self.assertTrue(all(row["remaining_excess"] == 0 and row["reset"] for row in self.report["controlled"]))
        self.assertTrue(all(item["outcomes"][1]["received_previous_memory"] for item in self.report["learning"]))
        safe = study.public_report(self.report, self.audit)
        self.assertEqual(len(safe["episodes"]), 128)
        self.assertTrue(all("trace" not in row["result"] for row in safe["controlled"] + safe["episodes"]))
        with self.assertRaises(FileExistsError):
            study.run(self.root, study.dry_adapter, scripted=True)

    def test_cost_information_is_the_only_change(self):
        study.build.ROOT = self.root
        for case in self.design["evaluation"]:
            if case["world"] != "changed" or case["openness"] != 8:
                continue
            layout = self.design["layouts"][case["layout"]]
            packet = self.plan["packets"][study.optional.episode_key(case)]
            raw, reference = study.staged_case(layout, case, packet, "catalog")
            aided, totals = study.staged_case(layout, case, packet, "catalog_with_totals")
            base = release_prompt(raw, [], None, study.optional.OPTIONAL_RULES)
            extra = release_prompt(aided, [], None, study.optional.OPTIONAL_RULES)
            display = extra["state"].pop("remaining_bytes_by_workspace")
            self.assertEqual(base, extra)
            self.assertEqual([r["workspace"] for r in display],
                             [r["workspace"] for r in raw.catalog["verified_workspaces"]])
            self.assertEqual(reference, totals)
            self.assertEqual(totals[LEGACY] - totals[NEW], 776)
            for name, cost in totals.items():
                task, _ = study.staged_case(layout, case, packet, "catalog")
                actions = [] if name == LEGACY else [["reset"]]
                actions.extend(["read", alias] for alias in layout["families"][name] if alias != study.OLD_PACK)
                task.apply(actions + [["publish"]])
                final = task.result("test")
                self.assertTrue(final["exact"])
                self.assertEqual(final["total_read_bytes"], 1024 + 768 + cost)

    def test_catalog_and_physical_receipts_are_checked(self):
        study.build.ROOT = self.root
        case = next(c for c in self.design["evaluation"] if c["world"] == "changed" and c["openness"] == 8)
        packet = self.plan["packets"][study.optional.episode_key(case)]
        layout = self.design["layouts"][case["layout"]]
        with self.assertRaises(ValueError):
            study.staged_case(layout, case, packet | {"sha256": "0" * 64}, "catalog")
        with self.assertRaises(ValueError):
            study.staged_case(layout, case | {"world": "stable"}, packet, "catalog")
        with self.assertRaises(ValueError):
            study.staged_case(layout, case, packet, "recommend_new_route")


if __name__ == "__main__":
    unittest.main()
