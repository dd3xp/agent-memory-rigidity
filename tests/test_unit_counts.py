"""Public end-to-end, small enumeration and split-unit counterexamples."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations_with_replacement, product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import unit_counts as uc

check = uc.PORTABLE
BINS = check["BINS"]


class PolynomialTail(unittest.TestCase):
    def test_all_signed_tables_to_six_units(self):
        for n in range(1, 7):
            for row in combinations_with_replacement(BINS, n):
                threshold = abs(sum(row))
                extreme = sum(abs(sum(d*s for d, s in zip(row, signs))) >= threshold
                              for signs in product((-1, 1), repeat=n))
                actual = check["tail"]([row.count(d) for d in BINS])
                self.assertEqual(actual["net"], sum(row))
                self.assertEqual(Fraction(actual["two_sided_p"]), Fraction(extreme, 2**n))

    def test_zeros_are_still_units(self):
        self.assertEqual(check["tail"]([0, 0, 32, 0, 0])["two_sided_p"], "1")
        with self.assertRaisesRegex(ValueError, "exchange unit"):
            check["measure"](32, [[0]*3, [0, 31, 0], [0]*3])

    def test_invalid_bins(self):
        for h in ([0]*5, [1]*4, [1, 1, -1, 0, 1], [0, False, 5, 4, 0], [0, 0, 0, 1.0, 0]):
            with self.assertRaises(ValueError):
                check["tail"](h)

    def test_same_totals_different_pairing(self):
        separate = check["measure"](28, [[0]*3, [0, 26, 3], [0, 3, 0]])
        together = check["measure"](28, [[0]*3, [0, 29, 0], [0, 0, 3]])
        self.assertEqual(separate["invalid_split"], together["invalid_split"])
        self.assertEqual(separate["net"], together["net"])
        self.assertEqual(separate["two_sided_p"], "1/32")
        self.assertEqual(together["two_sided_p"], "1/4")

    def test_misgrouping_can_go_either_way(self):
        a = check["measure"](28, [[0]*3, [0, 29, 0], [0, 0, 3]])
        b = check["measure"](32, [[0]*3, [0, 26, 0], [3, 3, 0]])
        for r, direction in ((a, 1), (b, -1)):
            split = r["invalid_split"]
            self.assertEqual(r["net"], split["net"])
            self.assertGreater(direction * (Fraction(r["two_sided_p"]) - Fraction(split["two_sided_p"])), 0)


class AssignmentDesign(unittest.TestCase):
    def test_count_only_actual_old_product(self):
        self.assertEqual(uc.event(30, None, {}), 0)
        self.assertEqual(uc.event(30, "both", {}), 1)
        self.assertEqual(uc.event(31, "both", {}), 0)
        self.assertEqual(uc.event(31, "neither", {}), 1)
        self.assertEqual(uc.event(27, "neither", {}), 1)

    def test_signed_rival_error(self):
        obs = {"goal": "east"}
        scores = [uc.event(28, k, obs) for k in ("neither", "both", "east", "west", None)]
        self.assertEqual(scores, [1, -1, 0, 0, 0])
        self.assertEqual(uc.components(28, {"east": 1, "west": -1}), (1, 1))

    def test_minimum_joint_delivery(self):
        q = {("facts", "critical"): 12288, ("facts", "tolerated"): 0,
             ("note", "critical"): 12288, ("note", "tolerated"): 0}
        self.assertEqual(uc.components(29, q), (1, -1))
        for fee in (None, 0, 12289):
            q["facts", "critical"] = fee
            self.assertEqual(uc.components(29, q), (0, -1))
        self.assertIsNone(uc.event(29, None, {"delivered": False, "work": 0}))

    def test_visibility_cancellation(self):
        q = {("off", False): 0, ("off", True): 0, ("stale", True): 1, ("stale", False): 1}
        self.assertEqual(uc.components(32, q), (1, -1))
        self.assertIsNone(uc.role(32, {"arm": "current"}))
        self.assertIsNone(uc.role(31, {"arm": "stale"}))
        self.assertIs(uc.role(33, {"arm": "stale", "augmented": False}), False)

    def test_unresolved_and_duplicate(self):
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            uc.replay(31, {}, {}, {"slot": 0}, {"slot": 0, "terminal": "unknown", "commands": None}, {})
        with self.assertRaisesRegex(ValueError, "Repeated"):
            uc.insert({False: 0}, False, 1)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            uc.components(32, {("off", False): 1})

    def test_shared_material_mismatch(self):
        src = uc.load(uc.ROOT/"release-v32-competing-visibility/plan.json")
        copy = uc.load(uc.ROOT/"release-v33-facts-workflow/plan.json")
        uc.verify_overlap(src, copy)
        copy["schedule"][0]["sequence"][0]["menu_seed"] += 1
        with self.assertRaisesRegex(ValueError, "Unpaired"):
            uc.verify_overlap(src, copy)


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.full = uc.synthesize()
        cls.rows = cls.full["studies"]

    def test_release(self):
        self.assertEqual(self.full, uc.load(uc.KIT / "counts.json"))
        self.assertEqual(self.rows, check["check_file"](uc.KIT / "counts.json"))
        self.assertEqual(sum(r["decisions"] for r in self.rows.values()), 1456)
        self.assertEqual(sum(r["primary"] for r in self.rows.values()), 864)

    def test_v28_and_v32_are_opposite(self):
        a, b = (self.rows[v]["result"] for v in ("28", "32"))
        self.assertEqual(a["signed"], [0, 1, 13, 14, 4])
        self.assertEqual(a["two_sided_p"], "1/16384")
        self.assertEqual(a["invalid_split"]["two_sided_p"], "3/524288")
        self.assertEqual(b["signed"], [0, 3, 22, 7, 0])
        self.assertEqual(b["two_sided_p"], "11/32")
        self.assertEqual(b["invalid_split"]["two_sided_p"], "1168527/2097152")

    def test_enrollment_and_unknown_commands(self):
        v = self.rows["30"]
        self.assertEqual((v["planned"], v["eligible"]), (64, 48))
        self.assertEqual(v["histories"], dict(listed=8, qualified=7, used=6, reused_from_32=0))
        self.assertEqual(self.rows["33"]["histories"]["reused_from_32"], 8)
        self.assertEqual(sum(r["primary_outcomes"]["unparsed"] for r in self.rows.values()), 6)

    def test_changed_table_even_with_same_total(self):
        changed = deepcopy(self.full)
        grid = changed["studies"]["28"]["components"]
        grid[2][2] -= 1
        grid[1][1] -= 1
        grid[1][2] += 1
        grid[2][1] += 1
        with self.assertRaisesRegex(ValueError, "Mismatch"):
            check["verify"](changed)

    def test_missing_file_and_wrong_bytes(self):
        with TemporaryDirectory() as folder:
            p = Path(folder) / "counts.json"
            with self.assertRaises(FileNotFoundError):
                check["check_file"](p)
            p.write_bytes((uc.KIT / "counts.json").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "Wrong counts"):
                check["check_file"](p)
