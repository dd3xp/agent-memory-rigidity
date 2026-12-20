"""Stress the alternative v17 trajectory accountant using scripted decisions only."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.persistence_replay import projection
from rigidity_benchmark.withdrawal_audit import audit, signs
from rigidity_benchmark.withdrawal_design import prepare
from rigidity_benchmark.withdrawal_policy import summarize
from rigidity_benchmark.withdrawal_trial import run
if __package__:
    from .test_withdrawal_trial import fallback, maximum_adapter
else:
    from test_withdrawal_trial import fallback, maximum_adapter


def sample(adapter):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)/"sample"
        prepare(root)
        report, _ = run(root, adapter, scripted=True)
    episodes = projection(report)["episodes"]
    return episodes, *summarize(episodes)


class Accounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = sample(maximum_adapter)

    def test_display_groups_do_not_interleave_copy_controls(self):
        from rigidity_benchmark.withdrawal_figure import display_columns
        self.assertEqual(display_columns(), (("shared", 1), ("distinct", 2), ("distinct", 3), ("distinct", 4),
                                             ("copies", 2), ("copies", 3), ("copies", 4)))

    def test_every_pair_and_shared_prefix(self):
        rows, check = audit(*self.data)
        self.assertEqual(len(rows), 112*4)
        self.assertEqual(check["changed"]["gate"]["first_by_delivery"], {"wrong/1": 56})
        self.assertEqual(check["changed"]["always"]["first_by_delivery"], {"wrong/0": 56})
        self.assertEqual(check["changed"]["gate"]["fees"], 56*512)
        self.assertEqual(check["changed"]["gate"]["catalog"], 56*768)
        self.assertEqual(check["primary"]["permutations"], 2**56)

    def test_invalid_and_missing_branches_count(self):
        rows, check = audit(*sample(fallback))
        self.assertEqual(len(rows), 448)
        self.assertEqual(check["primary"]["p_two_sided"], 1)
        self.assertGreater(check["stable"]["bare"]["no_publish"], 0)

    def test_reject_duplicate_cost_drift_and_truncated_sign_test(self):
        episodes, assigned, scores = deepcopy(self.data)
        first = episodes[0]
        with self.assertRaisesRegex(ValueError, "assignment"):
            audit([first]*112, assigned, scores)
        event = next(a for a in first["branches"]["note"]["second"]["result"]["trace"]
                     if a["status"] == "read")
        event["charged_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "mismatch"):
            audit(episodes, assigned, scores)
        event["charged_bytes"] -= 1
        scores["primary"]["extreme"] -= 1
        with self.assertRaisesRegex(ValueError, "sign distribution"):
            audit(episodes, assigned, scores)

    def test_signs_against_brute_force(self):
        for n in range(11):
            draws = [sum(z) for z in product((-1, 1), repeat=n)]
            for i in range(n+1):
                d = [-1]*i + [1]*(n-i) + [0, 0]
                hits = sum(abs(z) >= abs(sum(d)) for z in draws)
                self.assertEqual(signs(d), (hits, 2**n, Fraction(hits, 2**n)))
