import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.paper.fragment_check import TABLES, compare, encode, tables


class TableTests(unittest.TestCase):
    def test_published_information(self):
        compare(tables())

    def test_edited_cell_rejected(self):
        with TemporaryDirectory() as tmp:
            rows = [dict(count=1)]
            path = Path(tmp) / "case.csv"
            path.write_bytes(encode(rows))
            compare({"case": rows}, path.parent)
            rows[0]["count"] = 2
            with self.assertRaises(ValueError):
                compare({"case": rows}, path.parent)

    def test_complete_layout_receipt(self):
        with (TABLES / "routes.csv").open(encoding="ascii", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual([(int(r["methods"]), int(r["rotation"])) for r in rows],
                         [(1, 0)] + [(w, i) for i in range(3) for w in (2, 3, 4)])
        self.assertEqual(sum(int(r["submissions"]) for r in rows), 5120)
        self.assertEqual(sum(int(r["correct"]) for r in rows), 1280)
        for r in rows:
            self.assertEqual((r["menus"], r["packet_sets"], r["work_each"]), ("1", "1", "13056"))
