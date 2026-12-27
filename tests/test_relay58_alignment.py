"""Independent examples of a last action that belongs to a different branch."""

from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v58-relay-balanced"
module = runpy.run_path(str(ROOT/"branch_alignment.py"))


class Alignment(unittest.TestCase):
    def analyze(self, fix, aliases=0):
        routes = dict(left="ABCDEF", right="ABCDGH")
        routes.update({str(k): "ABCDGH" for k in range(aliases)})
        return module["wrong_set"](routes, "left", "", "ABCDEFGH", set("AB"), set("AB"), fix)

    def test_inverse_and_aliases(self):
        # After ABCDEF the answer is GH. After ABCDGH it is EF.
        counts, refs = self.analyze("EF")
        self.assertEqual(counts["alternate_best"], 1)
        self.assertEqual(counts["same_cost_alternate"], 1)
        self.assertEqual(counts["exact_previous"], 0)
        self.assertEqual(refs, dict(error_counts=Fraction(1, 45), directions=Fraction(1, 15),
                                    directions_and_overlap=Fraction(1, 6)))
        self.assertEqual(self.analyze("FE", 12), (counts, refs))

    def test_repeat_need_not_fit_another_branch(self):
        counts, refs = self.analyze("AB")
        self.assertEqual(counts["exact_previous"], 1)
        self.assertEqual(counts["alternate"], 0)
        self.assertEqual(refs["directions_and_overlap"], 0)

    def test_correct_or_malformed_is_not_a_wrong_set(self):
        for item in ("GH", "HH", "Q"):
            with self.assertRaises(ValueError):
                self.analyze(item)

    def test_published_margins(self):
        for number, folder in ((57, ROOT.parent/"release-v57-relay-methods"), (58, ROOT)):
            stats = json.loads((folder/"aggregates.json").read_bytes())
            data = json.loads((ROOT/"branch-alignment.json").read_bytes())[str(number)]
            module["verify"](data, stats, number)
            for key in ("alternate", "extra", "invalid", "wrong_on_best"):
                forged = deepcopy(data)
                forged[0]["facts"][key] += 30
                with self.assertRaises(ValueError):
                    module["verify"](forged, stats, number)
