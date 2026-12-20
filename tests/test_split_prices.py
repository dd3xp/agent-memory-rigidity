from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark.review_routes import at_review, breadth
from rigidity_benchmark.split_control import process
from rigidity_benchmark.split_price_control import _mask, audit, mirrors
from rigidity_benchmark.split_prices import inspect, priced_request, reprice, run_script, schedules
from rigidity_benchmark.split_release import PAIRS, build
from rigidity_benchmark.split_tools import FINAL, LOOKUP


class PriceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.warm = build(self.root / "base", 196001, 197001, "distinct", 2, PAIRS[1])
        self.anchor = self.warm.case["anchor"]
        self.other, = set(self.warm.families) - {self.anchor}
        process(self.warm, self.anchor, PAIRS[0])
        self.base = at_review(self.warm, "cold")
        self.rates = schedules(list(self.base.families), self.anchor, self.other)

    def snapshot(self, role):
        return reprice(self.base, self.root / role, self.rates[role])

    def test_rotates_only_two_prices_and_no_synthetic_single_workspace_switch(self):
        self.assertEqual(schedules(["a"], "a", None), {"tie": {"a": 5888}})
        for invalid in (None, "a", "x"):
            with self.assertRaises(ValueError):
                schedules(list("ab"), "a", invalid)
        with self.assertRaises(ValueError):
            schedules(["a"], "a", "b")
        for width in (2, 3, 4):
            p = schedules(list("abcd"[:width]), "b", "a")
            self.assertEqual(set(p["tie"].values()), {5888})
            self.assertEqual(sorted(p["old"].values()), sorted(p["other"].values()))
            self.assertEqual({w for w in p["old"] if p["old"][w] != p["other"][w]}, {"a", "b"})
            self.assertEqual(p["old"]["a"], 6912)
            self.assertEqual(p["other"]["a"], 5888)

    def test_post_staging_prices_do_not_rewrite_sunk_history(self):
        original = deepcopy(self.base)
        for profile, winner in (("old", self.anchor), ("other", self.other), ("tie", None)):
            task = self.snapshot(profile)
            self.assertEqual(task.trail, original.trail)
            self.assertEqual(task.observation(), original.observation())
            self.assertEqual(task.artifact_bytes, 11776)
            reviewed = inspect(task, PAIRS[1])
            self.assertEqual(reviewed.observation()["actions_left"], 16)
            stats = breadth(reviewed)
            self.assertEqual(stats["minimum"], 12288)
            self.assertEqual(stats["best_methods"], 1 if winner else 2)
            for option in stats["options"]:
                self.assertEqual(option["work"], 12288 if winner in (None, option["workspace"]) else 14336)
        self.assertEqual(original, self.base)

    def test_reject_warm_cache_and_repriced_learning_receipts(self):
        with self.assertRaisesRegex(ValueError, "expired cache"):
            reprice(self.warm, self.root / "warm", self.rates["old"])
        self.base.trail[0]["charged_bytes"] += 1024
        with self.assertRaisesRegex(ValueError, "Original receipt"):
            self.snapshot("other")

    def test_reject_damaged_physical_read(self):
        reviewed = inspect(self.snapshot("other"), PAIRS[1])
        key = next(iter(reviewed.families[self.other]))
        (reviewed.root / key).write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "Physical artifact"):
            breadth(reviewed)

    def test_reject_hidden_history_and_target_changes(self):
        task = self.snapshot("other")
        for field in ("actions_used", "trail", "case"):
            damaged = deepcopy(task)
            if field == "actions_used":
                damaged.actions_used += 1
            elif field == "case":
                damaged.case["target_sha256"] = "f"*64
            else:
                damaged.trail[0]["side_channel"] = True
            with self.assertRaisesRegex(ValueError, "residual state"):
                priced_request(self.base, damaged, LOOKUP, facts=[], note=None)

    def test_reject_second_price_signal_and_stale_catalog(self):
        task = self.snapshot("other")
        with self.assertRaisesRegex(ValueError, "assigned target"):
            inspect(task, PAIRS[2])
        reviewed = inspect(task, PAIRS[1])
        stale = deepcopy(reviewed)
        stale.catalog["verified_workspaces"][0]["bytes_per_artifact"] += 1024
        reviewed.trail[-1]["price_hint"] = "left"
        for bad in (stale, reviewed):
            with self.assertRaisesRegex(ValueError, "Inspection"):
                priced_request(self.base, bad, FINAL, facts=[], note=None)

    def test_price_mask_excludes_paid_history_and_method(self):
        # Match both menu occurrences after inspection, leaving every receipt untouched.
        pair = [priced_request(self.base, inspect(self.snapshot(role), PAIRS[1]),
                               FINAL, facts=[], note=None) for role in ("old", "other")]
        ref, twin = pair
        self.assertNotEqual(ref.payload_sha256, twin.payload_sha256)
        self.assertEqual(_mask(ref, "bytes_per_artifact"), _mask(twin, "bytes_per_artifact"))
        self.assertNotEqual(_mask(ref, "kind"), _mask(twin, "kind"))
        twin.content["actual_tool_receipts"][0]["charged_bytes"] += 1024
        self.assertNotEqual(_mask(ref, "bytes_per_artifact"), _mask(twin, "bytes_per_artifact"))

    def test_correct_and_stale_orders_on_the_same_physical_route(self):
        task = inspect(self.snapshot("other"), PAIRS[1])
        data = priced_request(self.base, task, FINAL, facts=[], note=None).content
        good, bad = (run_script(task, data, policy, self.other) for policy in ("stay", "old_orders"))
        self.assertTrue(good["delivered"])
        self.assertFalse(bad["delivered"])
        self.assertEqual(bad["work"], good["work"])
        self.assertEqual(bad["work"], 14336)
        self.assertFalse(good["method_switch"] or bad["method_switch"])
        self.assertFalse(task.published)

    def test_all_cells_and_mirrored_regret(self):
        a = audit(self.root / "controls")
        self.assertEqual((a["model_calls"], a["source_histories"], a["worlds"],
                          a["matched_wire_quartets"], len(a["panels"])), (0, 4, 304, 456, 19))
        self.assertEqual(sum(r["strictly_better"] for r in a["panels"].values()), 72)
        for label, row in a["panels"].items():
            self.assertEqual(row["edits"], dict(neither=4, west=4, east=4, both=4))
            p = row["policies"]
            self.assertEqual((p["old_orders"]["delivered"], p["old_orders"]["failed"]), (4, 12))
            self.assertEqual(p["old_orders"]["failed_work"], 12 * (14336 if label.endswith("other") else 12288))
            if label == "shared-1-tie":
                self.assertNotIn("switch", p)
            else:
                self.assertEqual(p["switch"]["method_switches"], 12 if label.startswith("distinct") else 0)
            if label.endswith("tie"):
                self.assertNotIn("opposite", p)
                self.assertTrue(all(s["avoidable_work_delivered"] == 0 for s in p.values()))
        for policy, expected in (("cheapest", (0, 72, 0)), ("opposite", (72, 0, 294912)),
                                 ("stay", (0, 0, 147456)), ("switch", (72, 72, 147456))):
            both = a["mirrored_repairs"][policy]
            self.assertEqual([v["repairs"] for v in both.values()], [72, 72])
            self.assertEqual((both["old"]["workspace_switches"], both["other"]["workspace_switches"],
                              sum(v["avoidable_work"] for v in both.values())), expected)
        for key in ("historical", "trail", "saved_experience", "sha256", "payload", "actual_tool"):
            self.assertNotIn(key, json.dumps(a))
        a["panels"]["distinct-2-other"]["policies"]["cheapest"]["failed"] = 1
        with self.assertRaisesRegex(ValueError, "non-deliveries"):
            mirrors(a["panels"])


if __name__ == "__main__":
    unittest.main()
