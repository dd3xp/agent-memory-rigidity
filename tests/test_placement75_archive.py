"""A file-only ZIP drops the empty results folder after the interrupted practice."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from research.placement75_archive import restore_third_results
from rigidity_benchmark.structure72_split import file_digest


class ThirdSegment(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        source = root / "original"
        (source / "rpc/results").mkdir(parents=True)
        with ZipFile(root / "sample.zip", "w") as z:
            for name in ("suite/boundary.json", "rpc/requests/formal-0514.body",
                         "rpc/requests/formal-0514.json", "rpc/attempts/formal-0514.attempt-1.json",
                         "rpc/attempts/formal-0514.attempt-1.started",
                         "rpc/attempts/formal-0514.attempt-1.response"):
                p = source / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"" if name.endswith("response") else b"{}")
                z.write(p, name)
        self.pin = file_digest(source)
        self.third = root / "extracted"
        with ZipFile(root / "sample.zip") as z:
            z.extractall(self.third)
        self.out = self.third / "rpc/results"

    def test_restore_empty_directory_only(self):
        self.assertFalse(self.out.exists())
        restore_third_results(self.third, self.pin)
        self.assertEqual(list(self.out.iterdir()), [])
        self.assertEqual(file_digest(self.third), self.pin)

    def test_changed_file(self):
        (self.third / "suite/boundary.json").write_bytes(b"[]")
        self.assertRaises(ValueError, restore_third_results, self.third, self.pin)
        self.assertFalse(self.out.exists())

    def test_missing_record_even_with_new_digest(self):
        (self.third / "rpc/requests/formal-0514.json").unlink()
        self.assertRaises(ValueError, restore_third_results, self.third, file_digest(self.third))
        self.assertFalse(self.out.exists())

    def test_unexpected_result_preserved(self):
        self.out.mkdir()
        p = self.out / "unexpected"
        p.write_bytes(b"x")
        self.assertRaises(ValueError, restore_third_results, self.third, file_digest(self.third))
        self.assertEqual(p.read_bytes(), b"x")

    def test_nonempty_response(self):
        (self.third / "rpc/attempts/formal-0514.attempt-1.response").write_bytes(b"x")
        self.assertRaises(ValueError, restore_third_results, self.third, file_digest(self.third))
        self.assertFalse(self.out.exists())
