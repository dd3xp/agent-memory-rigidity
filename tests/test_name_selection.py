import json
from itertools import product
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree

from research.paper import name_selection as study
from research.paper.name_geometry import EXCHANGE, move


class SelectionTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.public = Path(study.__file__).parent
        cls.stats = study.calculate()
        cls.pairs = list(study.matching())
        cls.example = min(cls.pairs, key=study.rank)

    def test_snapshot(self):
        saved = json.loads((self.public / "name-selection.json").read_bytes())
        self.assertEqual(self.stats, saved)

    def test_no_original_disconnected_cases_left_in_selection(self):
        self.assertEqual(self.stats["frozen"],
                         dict(total=32, selected={"3": 7, "4": 11},
                              excluded={"3": 4, "disconnected": 10}))
        self.assertEqual(self.stats["generator"],
                         dict(total=118, selected={"3": 26, "4": 20},
                              excluded={"3": 32, "disconnected": 40}))

    def test_enumerate_all_binary_actions_on_every_constructed_sheet(self):
        # Independent of the volume-only shortcut and the solver in the generator.
        amounts = (17, 17, 17, 17, 17, 23, 23)
        for v in {v for pair in self.pairs for v in pair}:
            valid = set()
            for bits in product([0, 1], repeat=7):
                roles = tuple(i for i, flag in enumerate(bits) if flag)
                if sum(amounts[i] for i in roles) != 57:
                    continue
                if 43 <= sum(10 + v[i] for i in roles) <= 45:
                    valid.add(roles)
            self.assertEqual(valid, study.family(v))
            self.assertEqual({move(EXCHANGE, t) for t in valid}, valid)

    def test_gap_and_crossings(self):
        counts = self.stats["crossings"]
        self.assertEqual(counts["frozen"], {"0": 10, "2": 14, "4": 8})
        self.assertEqual(counts["bank_eight_volumes"], {"0": 400, "2": 244, "4": 1408})
        for x, y, _ in self.pairs:
            self.assertGreater(abs(x[5] - x[6]), 2)
            self.assertLessEqual(abs(y[5] - y[6]), 2)
            self.assertEqual(study.bridges(study.family(x)), 0)
            self.assertGreater(study.bridges(study.family(y)), 0)

    def test_equal_profiles_and_common_larger_set(self):
        self.assertEqual(len(self.pairs), len(set((x, y) for x, y, _ in self.pairs)))
        self.assertEqual(len(self.pairs), 148)
        for x, y, wide in self.pairs:
            self.assertEqual(sum(x), sum(y))
            self.assertEqual(sum(x), sum(wide))
            f, g, h = map(study.family, (x, y, wide))
            self.assertEqual((len(f), len(g), len(h)), (8, 8, 16))
            self.assertLess(f | g, h)
            self.assertEqual(study.profile(f), study.profile(g))
            self.assertIsNone(study.shortest(f, False))
            self.assertEqual(study.shortest(g, True), 4)

    def test_first_two_synthetic_edits_match_before_paths_diverge(self):
        x, y, wide = self.example
        f, g = map(study.family, (x, y))
        self.assertEqual(len(f & g), 6)
        self.assertEqual(study.greedy(f), study.greedy(g)[:3])
        self.assertEqual(list(map(study.fee, study.greedy(f))), [34, 30, 28])
        self.assertEqual(list(map(study.fee, study.greedy(g))), [34, 30, 28, 24, 22])
        self.assertEqual(study.shortest(f, True, 2), 2)
        self.assertEqual(study.distance(study.A, study.B), 3)
        for eight in (x, y):
            self.assertEqual(sum(eight[i]+10 for i in study.A), 45)
            self.assertEqual(sum(eight[i]+10 for i in study.B), 43)
            study.check_sheet(eight, wide)

    def test_rendered_vertices_and_prices(self):
        root = ElementTree.parse(self.public / "name-selection.svg").getroot()
        texts = [t.text for t in root.findall(".//{*}text")]
        rows = [(s, int(texts[i-1])) for i, s in enumerate(texts) if "·" in s]
        self.assertEqual(len(rows), 16)
        for i, v in enumerate(self.example[:2]):
            actual = sorted(rows[i*8:(i+1)*8])
            truth = sorted(("·".join(str(j+1) for j in t), study.fee(t)) for t in study.family(v))
            self.assertEqual(actual, truth)
