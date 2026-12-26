import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from research.paper import ledger_bundle as bundle


class PortableChecks(TestCase):
    def test_exact_public_inputs(self):
        panels = bundle.inputs()
        for panel in panels.values():
            self.assertEqual(set(panel), {"sheets", "available", "common", "transitions"})
            self.assertEqual(len(panel["sheets"]), 6)
            for block in panel["sheets"]:
                self.assertEqual(set(block), {"amounts", "growing", "offsets"})
        self.assertEqual(sum(r[0] for r in panels["v45_up"]["available"]), 16)
        primary = [r for k, p in panels.items() if k.startswith("v46") for r in p["available"]]
        self.assertEqual((sum(r[0] for r in primary), sum(r[1] for r in primary)), (36, 7))

    def test_switched_rates_keep_feasibility(self):
        a, b = (bundle.inputs()[k]["sheets"] for k in ("v46_up", "v46_same"))
        for x, y in zip(a, b, strict=True):
            self.assertEqual(x["amounts"], y["amounts"])
            self.assertEqual(x["growing"], y["growing"])
            self.assertEqual(x["offsets"], [-v for v in y["offsets"]])

    def test_hash_pinned_control(self):
        original = Path.read_bytes
        def corrupt(path):
            return original(path) + (b" " if path.name == "control.json" else b"")
        with patch.object(Path, "read_bytes", corrupt), self.assertRaises(ValueError):
            bundle.frozen(44)

    def test_no_records_in_zip(self):
        data = bundle.build()
        self.assertEqual(hashlib.sha256(data).digest(), hashlib.sha256(bundle.build()).digest())
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            self.assertEqual(sorted(archive.namelist()), sorted([
                "audit/__init__.py", "audit/ledger_edits.py", "audit/ledger_checks.py",
                "inputs.json", "verify.py", "limits.csv", "opportunities.csv", "disclosure.csv"]))
            reduced = json.loads(archive.read("inputs.json"))
            self.assertEqual(sorted(reduced), list("ABCD"))
            for field in ("owner", "names", "sequence", "plan", "slot", "actions", "outcome"):
                self.assertNotIn('"' + field + '"', json.dumps(reduced))
            for name in bundle.TABLES:
                rows = list(csv.DictReader(archive.read(name).decode().splitlines()))
                self.assertEqual({r["panel"] for r in rows}, set("ABCD"))

    def test_reject_edited_table(self):
        with TemporaryDirectory() as tmp:
            for file in bundle.TABLES:
                (Path(tmp) / file).write_bytes((bundle.OUTPUT / file).read_bytes())
            (Path(tmp) / "limits.csv").write_bytes(b"edited\n")
            with patch.object(bundle, "OUTPUT", Path(tmp)), self.assertRaises(ValueError):
                bundle.verify()
