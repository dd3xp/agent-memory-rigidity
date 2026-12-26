from pathlib import Path
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from research.paper.capsule import bundle, safe_path


class ReproductionBundle(TestCase):
    def test_boundary(self):
        for bad in ("../result.json", "/result.json", "folders/../summary.json",
                    "log.txt", "C:/study/summary.json", "data\\.private.csv", "summary.json:stream"):
            with self.subTest(bad), self.assertRaises(ValueError):
                safe_path(bad)

    def test_standalone_and_corrupt_member(self):
        first = bundle()
        self.assertEqual(bundle(), first)
        with TemporaryDirectory() as td:
            root = Path(td)
            (root/"packet.zip").write_bytes(first)
            with ZipFile(root/"packet.zip") as z:
                self.assertTrue(all((root/n).resolve().is_relative_to(root.resolve()) for n in z.namelist()))
                z.extractall(root)
            command = [sys.executable, "-I", "-B", str(root/"verify.py")]
            clean = run(command, cwd=root, capture_output=True, timeout=45)
            self.assertEqual(clean.returncode, 0, clean.stderr[-200:])
            self.assertRegex(clean.stdout, rb"Verified [0-9]+ analyses")
            self.assertIn(b"Masked comparisons reproduced", clean.stdout)
            target = root/"research/paper/evidence-index.json"
            target.write_bytes(target.read_bytes()+b" ")
            modified = run(command, cwd=root, capture_output=True, timeout=45)
            self.assertNotEqual(modified.returncode, 0)
            self.assertIn(b"Incorrect file", modified.stderr)
