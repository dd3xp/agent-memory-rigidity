import csv
import io
import unittest
from copy import deepcopy
from itertools import product

from research.paper import model_transfer as sources
from research.paper import paired_readers as readers
from research.paper.acquisition_roles import read


def csv_rows(blob):
    return list(csv.DictReader(io.StringIO(blob.decode())))


class ModelRoles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = sources.products()
        cls.checked = read(sources.DATA / "archive-counts.json")

    def test_roundtrip(self):
        for name, blob in self.files.items():
            self.assertEqual((sources.DATA / name).read_bytes(), blob, name)

    def test_scope_and_direction(self):
        studies = csv_rows(self.files["histories.csv"])
        central = [x for x in studies if x["scope"] == "index"]
        self.assertEqual(len(central), 13)
        self.assertEqual([x["version"] for x in central if x["reader_change"] == "1"], ["2"])
        self.assertEqual(sum(int(x["new_used"]) for x in central), 94)
        self.assertEqual(sum(int(x["used"]) for x in central), 134)
        outcomes = csv_rows(self.files["outcomes.csv"])
        self.assertEqual(len(outcomes), 14)
        self.assertEqual([x["source"] for x in outcomes if x["version"] == "35"], ["34", "34"])
        self.assertNotIn("47", {x["version"] for x in outcomes})

    def test_do_not_count_ungated_positions(self):
        x = deepcopy(self.checked["added"][0])
        x.update(assigned=64, controls=64, unpaired=220, masked_unique=64)
        with self.assertRaises(ValueError):
            sources.check_extra(x)

    def test_reject_novel_author_and_lost_reuse(self):
        for field, value in (("source", 35), ("written", 16), ("model", "other")):
            row = deepcopy(self.checked["added"][2])
            row[field] = value
            with self.assertRaises(ValueError):
                sources.check_extra(row)
        data = deepcopy(self.checked)
        data["shared"].pop()
        with self.assertRaises(ValueError):
            sources.study_rows(data)

    def test_dual_reader_scope(self):
        data = csv_rows(self.files["paired-readers.csv"])
        delivered = [x for x in data if x["measure"] == "delivery" and x["width"] == "all"]
        self.assertEqual(sum(int(x["layouts"]) for x in delivered), 248)
        self.assertEqual(sum(int(x["exposed"]) for x in delivered), 240)
        self.assertEqual(sum(int(x["layouts"]) for x in delivered if x["version"] == "7"), 8)

    def test_price_switch(self):
        whole, informed, joint, both = csv_rows(self.files["price-switch.csv"])
        self.assertEqual([x["layouts"] for x in (whole, informed, joint, both)], ["48", "39", "29", "25"])
        self.assertEqual(whole["origin_plus"], whole["transfer_plus"])
        self.assertEqual((whole["both_plus"], whole["opposite"]), ("4", "4"))
        self.assertEqual((joint["origin_work_delta"], joint["transfer_work_delta"]), ("19712", "-768"))
        self.assertEqual(whole["origin_work_delta"], "")


class Intersection(unittest.TestCase):
    def test_equal_totals_can_be_disjoint(self):
        groups = [{(reader, arm): int(arm == "procedure" and reader == hit)
                   for reader, arm in readers.CELLS} for hit in readers.READERS]
        observed = readers.compare(groups, int)
        self.assertEqual(observed["origin_plus"], observed["transfer_plus"])
        self.assertEqual(observed["both_plus"], 0)

    def test_compare_margins_with_exhaustive_enumeration(self):
        grid = {0: {0: (1, 1), 1: (0, 0), 2: (1, 0)}, 1: {0: (0, 0), 1: (1, 1), 2: (0, 1)}}
        def signature(items):
            return ([sum(i == a for i, j in items) for a in range(2)],
                    [sum(j == b for i, j in items) for b in range(3)])
        cells = list(product(range(2), range(3)))
        enumeration = [set(pos for pos, bit in zip(cells, bits) if bit)
                       for bits in product(range(2), repeat=6)]
        choices = []
        for r in range(2):
            observed = {(i, j) for i, j in cells if grid[i][j][r]}
            choices.append([s for s in enumeration if signature(s) == signature(observed)])
        possible = [len(a & b) for a, b in product(*choices)]
        result = readers.overlap_support(grid)
        self.assertEqual((result["minimum"], result["maximum"]), (min(possible), max(possible)))
        del grid[0][1]
        with self.assertRaises(ValueError):
            readers.overlap_support(grid)

    def test_per_world_bounds(self):
        rows = {x["world"]: x for x in csv_rows(readers.price_support())}
        self.assertEqual([(x["minimum"], x["observed"], x["maximum"]) for x in rows.values()],
                         [("2", "2", "5"), ("1", "2", "4")])
