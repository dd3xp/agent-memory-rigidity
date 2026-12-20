"""Check when an executed recipe is identifiable from an accepted release."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.competing_design import plan
from rigidity_benchmark.diversity_state import environment, presentation
from rigidity_benchmark.record_semantics import materialize
from rigidity_benchmark.release_equivalence import commute, equivalent, execute, verify
from rigidity_benchmark.split_release import PAIRS, build
from rigidity_benchmark.split_tools import menu


class TestReleaseEquivalence(TestCase):
    def test_hidden_suffix_with_multiple_versions(self):
        for flags in product((False, True), repeat=5):
            rows = [dict(id="a", value=i, visible=v) for i, v in enumerate(flags)]
            before = deepcopy(rows)
            base, events = [rows[0], dict(id="b", value=5, visible=False)], rows[1:]
            expected = materialize(base, events, "visible_events")
            new = commute(base, events)
            self.assertEqual(materialize(*new, "latest_state"), expected)
            self.assertEqual(materialize(*new, "visible_events"), expected)
            self.assertEqual(commute(*new), new)
            self.assertEqual(rows, before)

    def test_direction_and_catalog(self):
        group = plan()["schedule"][0]
        seed = group["menu_seed"]
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            for target, pair in enumerate(PAIRS):
                top = path/str(target)
                original = build(top/"orig", group["heldout"], seed, "distinct", 4, pair)
                task = environment(top/"before", original, pair, seed, 4, 0)
                body = presentation(task, "check", [], "test").wire_bytes()
                for mask in range(4):
                    root = top/str(mask)
                    ref = equivalent(root/"ref", original, mask)
                    trial = environment(root/"after", ref, pair, seed, 4, 0)
                    self.assertEqual(presentation(trial, "check", [], "test").wire_bytes(), body)
                    checks = verify(trial, target, mask)
                    self.assertEqual(checks["accepted_paths"], (8, 16, 16, 32)[mask])
                    self.assertEqual(checks["products"], (4, 2, 2, 1)[mask])
                    if mask == 2:
                        with self.assertRaises(ValueError):
                            equivalent(root/"ambiguous", ref, 0)
                with self.assertRaises(ValueError):
                    equivalent(top/"wrong", original, 4)

    def test_command_identity_survives_product_collision(self):
        group = plan()["schedule"][0]
        seed = group["menu_seed"]
        with TemporaryDirectory() as tmp:
            top = Path(tmp)
            orig = build(top/"source", group["heldout"], seed, "distinct", 4, PAIRS[0])
            for mask in range(4):
                ref = equivalent(top/str(mask)/"ref", orig, mask)
                task = environment(top/str(mask)/"task", ref, PAIRS[0], seed, 1, 0)
                first = menu(task)[0]
                prefix = ["read "+key for key in first["artifacts"]]
                trace = [dict(action=a, status=b) for a, b in zip(
                    ("read", "read", first["kind"], "publish"),
                    ("read", "read", "materialized", "rejected"), strict=True)]
                for index in (1, 2, 3):
                    commands = prefix + [" ".join((first["kind"], *PAIRS[index])), "publish"]
                    outcome = dict(delivered=False, submitted=("west", "east", "both")[index-1], work=12288, path=trace)
                    result = execute(task, dict(commands=commands, outcome=outcome, reference=0), 0, mask)
                    self.assertEqual(result["disagreement"], index)
                    self.assertEqual(result["delivered"], index & ~mask == 0)
                outcome["submitted"] = "east"
                with self.assertRaisesRegex(ValueError, "submission label"):
                    execute(task, dict(commands=commands, outcome=outcome, reference=0), 0, mask)
                absent = dict(delivered=False, submitted=None, work=0, path=[])
                self.assertFalse(execute(task, dict(commands=None, outcome=absent), 0, mask)["delivered"])
                missing = dict(absent, path=[dict(action="read", status="rejected")])
                row = dict(commands=["read unavailable"], outcome=missing)
                self.assertIsNone(execute(task, row, 0, mask)["disagreement"])
                row["outcome"]["work"] += 1
                with self.assertRaises(ValueError):
                    execute(task, row, 0, mask)
