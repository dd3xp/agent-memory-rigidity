"""Validate the release reader against fixed aggregate sources, including failure cases."""

import csv
import io
import json
import tempfile
import unittest
import zipfile
from fractions import Fraction
from itertools import permutations
from pathlib import Path
from unittest.mock import patch

from research.paper import ledger_bundle, numerical_bundle, review_files, side_bundle

RESULTS = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"


class PortableReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.paths = {}
        for role, content in (("basic", numerical_bundle.build(False)),
                              ("tariff", numerical_bundle.build(True)),
                              ("ledger", ledger_bundle.build()), ("side", side_bundle.build())):
            f = cls.root / (role + ".zip")
            f.write_bytes(content)
            cls.paths[role] = f
        cls.paths["feedback"] = RESULTS / "release-v10-repair" / "analysis" / "summary.json"

    def test_entire_roster(self):
        target = RESULTS / "identification-controls" / "opposed-workflows" / "endpoints.csv"
        with target.open(encoding="utf8", newline="") as stream:
            frozen = [(int(r["version"]), r["status"], int(r["included_units"]), int(r["positions"]),
                       int(r["raw_net"]), r["estimate"], r["two_sided"]) for r in csv.DictReader(stream)]
        rows = review_files.review(self.paths)
        self.assertEqual(len(rows), 14)
        self.assertEqual([(r.version, r.status, r.units, r.positions, r.net,
                           str(r.estimate), r.tail) for r in rows], frozen)

    def test_smallest_input_sets(self):
        def get(*roles):
            return review_files.review({k: self.paths[k] for k in roles})
        self.assertEqual(get("basic"), get("tariff"))
        self.assertEqual(get("ledger"), [])
        self.assertEqual(len(get("side")), 4)
        self.assertEqual(len(get("basic", "side")), 13)
        self.assertEqual(get("basic", "side", "feedback"), review_files.review(self.paths))

    def test_same_core_byte_for_byte(self):
        with zipfile.ZipFile(self.paths["basic"]) as a, zipfile.ZipFile(self.paths["tariff"]) as b:
            identical = {k for k in a.namelist() if a.read(k) == b.read(k)}
            self.assertEqual(len(identical), 34)
            self.assertEqual(set(a.namelist()) - identical, {"HOWTO.txt", "SHA256SUMS"})
            self.assertEqual(len(set(b.namelist()) - set(a.namelist())), 9)

    def test_wrong_versions_and_empty_input(self):
        with self.assertRaises(ValueError):
            review_files.review({})
        for key, other in permutations(self.paths, 2):
            with self.subTest(key=key, other=other), self.assertRaises(ValueError):
                review_files.review({key: self.paths[other]})

    def test_truncation_and_trailing_data(self):
        for key, path in self.paths.items():
            for bad in (path.read_bytes()[:-1], path.read_bytes() + b"X"):
                candidate = self.root / "part.dat"
                candidate.write_bytes(bad)
                with self.assertRaises(ValueError):
                    review_files.review({key: candidate})

    def test_equal_size_edited_table_in_valid_zip(self):
        for key in ("basic", "tariff", "ledger", "side"):
            original = self.paths[key].read_bytes()
            candidate = self.root / "changed.zip"
            with zipfile.ZipFile(io.BytesIO(original)) as src, zipfile.ZipFile(candidate, "w") as dst:
                first = next(n for n in src.namelist() if n.endswith(".csv"))
                for name in src.namelist():
                    data = src.read(name)
                    if name == first:
                        data = data[:1] + b"*" + data[2:]
                    dst.writestr(src.getinfo(name), data)
            self.assertEqual(candidate.stat().st_size, len(original))
            with zipfile.ZipFile(candidate) as z:
                self.assertIsNone(z.testzip())
            with self.assertRaises(ValueError):
                review_files.review({key: candidate})

    def test_all_pins_precede_zip_parsing(self):
        with patch.object(review_files, "core", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                review_files.review({"basic": self.paths["basic"], "side": self.paths["ledger"]})

    def test_tied_scene_weights(self):
        self.assertEqual(review_files.two_sided([0, 0, 0]), "1")
        self.assertEqual(review_files.two_sided([1, 2, -1]), "3/4")
        self.assertEqual(review_files.two_sided([2, 1, 0]), "1/2")

    def test_missingness_does_not_acquire_a_tail(self):
        rows = review_files.review({"basic": self.paths["basic"]})
        self.assertEqual([r.version for r in rows if not r.tail], [2, 45])

    def test_exclude_ambiguous_direction(self):
        # With one error per different pair and only one sign, gating is determined.
        row = dict(study=36, scenes=4, joint=3, different=2, blank_ok_diff=1, correct=5,
                   own=0, rival=2, double=0, absent=1)
        self.assertEqual(review_files.sparse(row).estimate, Fraction(-1, 8))
        for edit in (dict(own=1, rival=1), dict(different=1), dict(rival=1, double=1),
                     dict(blank_ok_diff=3), dict(joint=4)):
            with self.assertRaises(ValueError):
                review_files.sparse({**row, **edit})

    def test_equal_history_weight_differs_from_pooling(self):
        row, = review_files.review({"feedback": self.paths["feedback"]})
        self.assertEqual((row.units, row.estimate, row.tail), (28, Fraction(1, 32), "1"))
        self.assertNotEqual(row.estimate, Fraction(row.net, row.positions))

    def test_unseen_opposing_feedback_contributions_fail(self):
        data = json.loads(self.paths["feedback"].read_bytes())
        data["primary"]["randomization"]["nonzero_pairs"] += 2
        with self.assertRaises(ValueError):
            review_files.feedback(json.dumps(data))
