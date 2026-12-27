from fractions import Fraction
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import distant49_design as original
from rigidity_benchmark import distant49b_trial as trial
from rigidity_benchmark.distant49_aggregate import linear
from rigidity_benchmark.distant49_score import trend
from rigidity_benchmark.distant49b_score import aggregate, missing_bounds
from rigidity_benchmark.distant49b_sensitivity import bounds, check, six_differences


class Sensitivity(unittest.TestCase):
    def test_all_contrasts(self):
        slopes = set()
        for gaps in product((-1, 0, 1), repeat=4):
            value = six_differences(gaps)
            self.assertEqual(10*value, trend(gaps))
            slopes.add(10*value)
        self.assertEqual(slopes, set(range(-8, 9)))

    def test_censored_histories(self):
        for raw in ([], [0], [8], [-8, -8], [-1, -5, 0, 6, 4], [8]*22):
            self.assertEqual(bounds([Fraction(x, 10) for x in raw]), missing_bounds(linear(raw)))

    def test_private_row_reconstruction(self):
        p = original.build("12"*32)
        prior = [trial.acquire(g, trial.scripted)[0] for g in p["schedule"][:4]]
        prior[1]["note"] = None
        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp), p, trial.scripted, [1, 0]*96, prior=prior)
        counts = aggregate(p, report)
        self.assertEqual(check(report, counts)["histories"], 21)
        counts["cells"][0]["paired"]["total"] += 1
        with self.assertRaises(ValueError):
            check(report, counts)
