"""Offline package integrity and cross-table numerical guards."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from research.paper.aggregate_review import cross_tables, matched_bounds
from research.paper.numerical_bundle import FORBIDDEN, RENAME, build, inputs, members


class Review(unittest.TestCase):
    def test_cost_columns(self):
        results, stopped = cross_tables()
        self.assertEqual(results, {"prices": (18, 8, 96), "interrupted": (16, 6, 78), "exchange": (36, 7, 84)})
        self.assertEqual(stopped, (18, 16, 4, 8, 54, 102))

    def test_unobserved_pair_is_not_a_failure(self):
        row = dict(pairs=5, old=1, blank_old=0, joint_gap=18, other=6)
        self.assertEqual(matched_bounds(row, 6, 12), (6, 5, 0, 2, 6, 30))
        for changes in (dict(pairs=7), dict(blank_old=1), dict(other=0), dict(old=-1)):
            with self.assertRaises(ValueError):
                matched_bounds(row | changes, 6, 12)

    def test_stable_manifest(self):
        self.assertEqual(build(), build())
        payloads = members()
        self.assertEqual(len(payloads), len(inputs()) + 3)
        with zipfile.ZipFile(io.BytesIO(build())) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(sorted(archive.namelist()), sorted(payloads))
            for info in archive.infolist():
                self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0))
                self.assertEqual(archive.read(info), payloads[info.filename])
                self.assertFalse(info.extra or info.comment)
                self.assertNotIn("..", Path(info.filename).parts)
                self.assertFalse(Path(info.filename).is_absolute())

    def test_exclusions_and_neutral_paths(self):
        for file, data in members().items():
            self.assertNotIn(Path(file).name, ("decisions.csv", "pairs.csv", "result.json", "plan.json"))
            for key in RENAME:
                self.assertNotIn(key, file)
                self.assertNotIn(key.encode(), data)
            if file.endswith(".json"):
                json.loads(data)
        for example in (b"session_id", b"example@invalid", b"0" * 32, b"history_id"):
            self.assertIsNotNone(FORBIDDEN.search(example))

    def test_standalone_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            with zipfile.ZipFile(io.BytesIO(build())) as z:
                z.extractall(folder)
            def run():
                # Keep the child isolated even if the caller imports from a working repository.
                script = ("import sys,runpy\n"
                          "def stop(name, args):\n"
                          "    if name.startswith('socket.'): raise RuntimeError('offline')\n"
                          "sys.addaudithook(stop)\n"
                          "runpy.run_path('verify.py', run_name='__main__')")
                return subprocess.run([sys.executable, "-I", "-B", "-c", script], cwd=folder,
                                      capture_output=True, timeout=45)
            child = run()
            self.assertEqual(child.returncode, 0, child.stderr[-300:])
            self.assertIn(b"Verified members and passed tests", child.stdout)
            (folder / "extra.txt").write_bytes(b"unexpected")
            self.assertIn(b"Unexpected extraction contents", run().stderr)
            (folder / "HOWTO.txt").write_bytes(b"changed")
            self.assertIn(b"Changed member", run().stderr)
