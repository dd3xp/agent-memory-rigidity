import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from research.paper.side_bundle import build
from research.paper.side_review import TABLES, compare


class PortableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = build()

    def test_stable_contents(self):
        self.assertEqual(build(), self.payload)

    def test_explicit_allowlist(self):
        with zipfile.ZipFile(io.BytesIO(self.payload)) as z:
            allowed = {"side_review.py", "side_execution.py", "test_execution.py",
                       "verify.py", "counts.json"} | {x + ".csv" for x in TABLES}
            self.assertCountEqual(z.namelist(), allowed)
            data = json.loads(z.read("counts.json"))
            self.assertEqual(sum(map(len, data.values())), 35)
            for rows in data.values():
                for row in rows:
                    self.assertTrue(all(type(x) in (str, int) for x in row.values()))
                    self.assertFalse({"scene", "writer", "commands", "slot", "owner"} & row.keys())

    def test_changed_table_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(self.payload)) as z:
            data = json.loads(z.read("counts.json"))
            for name in TABLES:
                z.extract(name + ".csv", tmp)
            compare(data, tmp)
            (Path(tmp) / "overlap.csv").write_bytes(b"")
            with self.assertRaises(ValueError):
                compare(data, tmp)
