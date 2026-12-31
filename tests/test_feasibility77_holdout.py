"""Public examples are a permanent, all-or-none exclusion at the history level."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research import feasibility77_holdout as held
from rigidity_benchmark import feasibility77_design as d


class PermanentExclusions(unittest.TestCase):
    def test_disposable_and_previous(self):
        for domain in d.FIELDS:
            prior = held.matrix_holdout.exclusions(domain)
            public = held.fixtures(domain)
            self.assertEqual(len(public), 384)
            self.assertTrue(public.isdisjoint(prior))
            self.assertEqual(held.exclusions(domain), public | prior)
            for n in (1, 96):
                family = d.make_family(domain, d.FIXTURE_SEED, n)
                self.assertLessEqual(held.signatures(domain, family), public)

    def test_atomic_reservation_despite_reordering_and_clock_changes(self):
        for domain, field in d.FIELDS.items():
            family = d.make_family(domain, d.FIXTURE_SEED, 2)
            keys = set()
            self.assertTrue(held.reserve(domain, family, keys))
            snapshot = keys.copy()
            for task in family["practice"] + sum(family["tests"], []):
                task[field].reverse()
                for row in task[field]:
                    row[3] += 1
            self.assertFalse(held.reserve(domain, family, keys))
            self.assertEqual(keys, snapshot)
            subset = {min(keys)}
            self.assertFalse(held.reserve(domain, family, subset))
            self.assertEqual(len(subset), 1)
            bad = deepcopy(family)
            bad["tests"][1][0][field][0][2] += 1
            self.assertRaises(ValueError, held.reserve, domain, bad, set())

    def test_short_or_corrupt_index(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(held, "PROTOCOLS", Path(temp)):
            (Path(temp)/"feasibility-v77-route.sha256").write_text("1"*64 + "\n", encoding="ascii")
            self.assertRaises(ValueError, held.fixtures, "route")
