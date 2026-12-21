"""Require matching input bytes even when the workspace names happen to match."""
from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.symmetric40_pairs import _compare, _pair, paired
from tests import test_symmetric40_public as fixture


class ContentControls(TestCase):
    def test_symmetric_script_repeats_one_writer_on_both_targets(self):
        sample = fixture.Reproduction
        sample.setUpClass()
        self.addCleanup(sample.doClassCleanups)
        d = paired(sample.root)
        self.assertEqual(d["mirror_counts"]["writer_old_both"], 32)
        self.assertEqual(len(d["mirror_pairs"]), 48)
        self.assertEqual(len(d["scenes"]), 32)
        self.assertEqual(d["route_counts"], {"same_aliases": 32})
        self.assertTrue(all(row["off_ab"] == "same_aliases" for row in d["scenes"]))

    def test_aliases_and_bytes_are_separate(self):
        row = dict(submitted=0, methods=["m"], aliases=["a"], hashes=["one"], edges=[], work=5)
        cases = dict(work=6, hashes=["two"], aliases=["b"], methods=["n"], edges=[["read", 5]])
        for k, v in cases.items():
            other = deepcopy(row)
            other[k] = v
            self.assertEqual(_compare({"A": row, "B": other}, ["A", "B"]), "different_" + k)
        self.assertEqual(_compare({"A": row, "B": dict(row, submitted=None)}, ["A", "B"]), "missing")
        self.assertEqual(_compare({"A": row, "B": dict(row, methods=[])}, ["A", "B"]), "direct")

    def test_default_is_not_a_change(self):
        wrong = dict(submitted=0, delivered=False)
        right = dict(submitted=2, delivered=True)
        self.assertEqual(_pair(wrong, wrong, 1), "same_other")
        self.assertEqual(_pair(wrong, wrong, 0), "old_both")
        self.assertEqual(_pair(right, dict(right, submitted=1), None), "correct_both")
        self.assertEqual(_pair(wrong, dict(wrong, submitted=None), None), "missing")
