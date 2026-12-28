"""Synthetic refusal cases for a post-custody census. No network or real archives."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design, awm64_trial as trial
from rigidity_benchmark.awm64_interrupted import schedule
from rigidity_benchmark.awm64_roster import audit, ceiling, collisions
from rigidity_benchmark.durable_native import InfrastructurePause
from tests.test_awm64_interrupted import simulate_timeout


class RosterTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lane = "main31"
        cls.plan = design.build("b"*64)
        groups = cls.plan[cls.lane]
        cls.slots = [row["slot"] for _, row in schedule(groups)]
        cls.part = dict(unknown=cls.slots[7:8], unopened=cls.slots[8:])
        cls.counts = {
            "main31": dict(resolved=135, unresolved=1, physical=136, evaluations=7, histories=32, unopened=1016),
            "main35": dict(resolved=1152, unresolved=0, physical=1153, evaluations=1024, histories=32, unopened=0),
            "fee": dict(resolved=200, unresolved=0, physical=200, evaluations=80, histories=8, unopened=0),
        }
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            adapter = simulate_timeout(root, cls.plan, cls.lane, 7)
            try:
                trial.lane_run(root/"suite", cls.lane, groups, adapter)
            except InfrastructurePause:
                pass
            else:
                raise AssertionError("Synthetic timeout did not stop")
            cls.archive = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
                           if p.is_file()}

    def census(self, *, part=None, archive=None):
        data = self.archive if archive is None else archive
        return audit(self.plan, self.lane, self.counts, part or self.part, list(data), data.__getitem__)

    def test_full_frozen_order_preserves_unknown_and_unused_attempts(self):
        summary = self.census()
        self.assertEqual(summary["unknown"], 1)
        self.assertEqual(summary["verified_prefix"], 7)
        self.assertFalse(summary["dispatched"])
        self.assertEqual(summary["content"]["disjoint_singletons"], 1016)
        self.assertEqual(summary["budget"]["lane_physical_left"], 1144)
        self.assertEqual(summary["budget"]["lane_logical_left"], 1016)
        self.assertEqual(summary["budget"]["spare_after_one_per_unopened"], 128)
        self.assertEqual(summary["budget"]["batch_physical_spent"], 1489)

    def test_prior_resolved_or_unknown_never_returns_to_the_unopened_roster(self):
        for slot in self.slots[:8]:
            part = deepcopy(self.part)
            part["unopened"][0] = slot
            with self.assertRaises(ValueError):
                self.census(part=part)
        for field in ("unknown", "unopened"):
            part = deepcopy(self.part)
            part[field].pop()
            with self.assertRaises(ValueError):
                self.census(part=part)
        with self.assertRaises(ValueError):
            self.census(part=dict(self.part, unopened=sorted(self.part["unopened"])))

    def test_unexpected_late_evidence_even_without_a_result_is_rejected(self):
        slot = self.slots[8]
        for name in (f"requests/{slot}.body", f"attempts/{slot}.attempt-1.started",
                     f"attempts/{slot}.attempt-1.json", f"attempts/{slot}.attempt-1.response",
                     f"suite/main31/{slot}.json", f"results/{slot}.json",
                     f"results/{self.slots[7]}.json"):
            with self.assertRaises(ValueError):
                self.census(archive={**self.archive, name: b"{}"})

    def test_lost_intent_or_different_future_input(self):
        records = dict(self.archive)
        del records[f"attempts/{self.slots[7]}.attempt-1.started"]
        with self.assertRaises(ValueError):
            self.census(archive=records)
        path = "suite/main31/freeze.json"
        freeze = json.loads(self.archive[path])
        freeze["requests"][self.slots[-1]] = freeze["requests"][self.slots[-2]]
        with self.assertRaises(ValueError):
            self.census(archive={**self.archive, path: json.dumps(freeze).encode()})
        bad = {**self.archive, f"requests/{self.slots[7]}.body": b"{}"}
        with self.assertRaises(ValueError):
            self.census(archive=bad)

    def test_no_transfer_from_another_lane_or_unknown_refund(self):
        counts = deepcopy(self.counts)
        counts["main35"]["resolved"] -= 1
        self.assertEqual(ceiling(counts, self.lane)["lane_physical_left"], 1144)
        counts["main35"]["physical"] = 1281
        with self.assertRaises(ValueError):
            ceiling(counts, self.lane)
        for field in ("physical", "unresolved"):
            counts = deepcopy(self.counts)
            counts[self.lane][field] -= 1
            with self.assertRaises(ValueError):
                ceiling(counts, self.lane)

    def test_collisions_count_positions_without_substituting_or_pooling(self):
        a, b, c = (x*64 for x in "abc")
        self.assertEqual(collisions([a], [a, a, b, b, c]),
                         dict(matches_prior=2, repeats_among_new=4, disjoint_singletons=1))
        with self.assertRaises(ValueError):
            collisions([None], [a])
