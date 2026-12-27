"""Synthetic and public-only checks of the v48 cross-width analysis."""
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import crossed48_design as design
from rigidity_benchmark import crossed48_trial as trial
from rigidity_benchmark.crossed48_support import independent_check
from tests.test_crossed48 import distinguish


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "research" / "benchmark-results" / "identification-controls" / "note-transfer"
PUBLIC = runpy.run_path(str(CONTROL / "transfer.py"))
REVIEW = runpy.run_path(str(CONTROL / "review.py"))


def load(name):
    return json.loads((PUBLIC["SOURCE"] / name).read_bytes())


def flip(cell):
    return cell[2:] + cell[:2]


class PublicProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.counts = load("counts.json")
        cls.diagnostic = load("diagnostic.json")
        cls.output = json.loads((CONTROL / "grouped.json").read_bytes())
        cls.bounds = cls.output["possible_values"]

    def test_public_only(self):
        self.assertEqual(PUBLIC["release"](), self.output)
        self.assertEqual(self.bounds["ranked_at_8"], [2])
        self.assertEqual(self.bounds["ranked_at_16"], [3])
        self.assertEqual(self.bounds["ranked_at_both"], [2])
        self.assertEqual(self.bounds["forward"], [-5, -3, 3, 5])
        self.assertEqual(self.bounds["omit_largest"], [-1, 1])
        self.assertEqual(self.bounds["complete_only"], self.bounds["forward"])

    def test_closed_form_on_sparse_margins(self):
        # 8 has two nonzero ranks. Across widths their absolute weights are 4 and 1.
        # 16 also ranks the group where the first two jobs cancel.
        for key, weights in (("forward", [4, 1]), ("reverse", [2, 2]), ("rotated", [4, 1, 1])):
            possibilities = {sum(values) for values in product(*[(-w, w) for w in weights])}
            self.assertEqual(sorted(possibilities), self.bounds[key])

    def test_all_assignments_retain_the_original_exact_check(self):
        count = 0
        for pairs, dropped in PUBLIC["compatible"](self.counts, self.diagnostic):
            count += 1
            rows = [cell for pair in pairs for cell in pair]
            self.assertEqual(independent_check(rows), self.diagnostic["primary_support"])
            for key, value in PUBLIC["projections"](pairs, dropped):
                self.assertIn(-value if key not in ("maximum_absolute_block", "ranked_at_8",
                              "ranked_at_16", "ranked_at_both") else value, self.bounds[key])
        self.assertGreater(count, 0)

    def test_mirror_preserves_all_within_width_products(self):
        cells = list(product(range(3), repeat=4))
        for x, y in product(cells, repeat=2):
            self.assertEqual(PUBLIC["within"](x), PUBLIC["within"](flip(x)))
            for rotation in (True, False):
                score = PUBLIC["contrast"](x, y, rotate=rotation)
                self.assertEqual(score, PUBLIC["contrast"](flip(x), flip(y), rotate=rotation))
                self.assertEqual(-score, PUBLIC["contrast"](x, flip(y), rotate=rotation))

    def test_source_ties_never_rank_by_target(self):
        pairs = [((1, 0, 0, 1), (2, 0, 0, 1)), ((0, 0, 0, 0), (0, 0, 2, 2))]
        result = PUBLIC["compare"](pairs)
        self.assertEqual(result["source_ranked"], 0)
        self.assertEqual(result["forward"]["denominator"], 8)
        self.assertEqual(result["forward"]["numerator"], 0)
        self.assertEqual(result["rotated"]["numerator"], -3)

    def test_directions_and_omissions_keep_whole_blocks(self):
        q = PUBLIC["compare"]([((1, 0, 0, 0), (0, 0, 2, 2)),
                               ((1, 1, 0, 0), (0, 0, 0, 0)),
                               ((0, 0, 0, 2), (1, 0, 1, 1))])
        self.assertEqual(q["forward"]["numerator"], -3)
        self.assertEqual(q["reverse"]["numerator"], 1)
        self.assertEqual(q["forward"]["omit_one_numerator"], [-4, 1])
        self.assertEqual(q["forward"]["omit_one_denominator"], 8)
        self.assertEqual(q["both_ranked"], 2)

    def test_unsuitable_margins_fail_closed(self):
        for field, key in (("facts", "delivered"), ("facts", "optimal"), ("facts", "old"),
                           ("workflow", "delivered"), ("workflow", "delivered_regret")):
            wrong = deepcopy(self.counts)
            wrong["distinct"]["repriced_16"][field][key] += 1
            with self.assertRaises(ValueError):
                PUBLIC["derive"](wrong, self.diagnostic)
        wrong = deepcopy(self.diagnostic)
        wrong["distinct_width_contrasts"]["repriced"]["complete_block_work"]["numerator"] += 1
        with self.assertRaises(ValueError):
            PUBLIC["derive"](self.counts, wrong)

    def test_bad_cells_and_duplicate_margins(self):
        for value in (3, -1, True, 1.0):
            with self.assertRaises(ValueError):
                PUBLIC["compare"]([((0, 0, 0, 0), (0, 0, 0, value))])
        with self.assertRaises(ValueError):
            PUBLIC["compare"]([])
        wrong = deepcopy(self.counts)
        wrong["distinct"]["repriced_8"]["discordant_cells"] -= 1
        with self.assertRaises(ValueError):
            PUBLIC["derive"](wrong, self.diagnostic)

    def test_multiset_search_matches_exhaustive_small_panels(self):
        cells = list(product(range(3), repeat=4))
        brute = set()
        for a, b in product(cells, repeat=2):
            if (a + b).count(1) == 2 and (a + b).count(2) == 1:
                brute.add((a, b))
        search = [ab for p in PUBLIC["_multisets"](2, 2, 1) for ab in PUBLIC["_alignments"](p)]
        self.assertEqual(set(search), brute)
        self.assertEqual(len(search), len(brute))


class MatchedCosts(unittest.TestCase):
    def test_failed_controls_excluded_and_counted_once(self):
        study = [{"facts": [(0, 0, 19)], "left": [(1, 1, 34)] * 2, "right": [(0, 0, 9)] * 2}]
        result = REVIEW["ledger"](study)
        self.assertEqual(result["facts_missing"], 1)
        self.assertEqual(result["facts_failed_work"], 19)
        self.assertEqual(result["note_failed_work"], 18)
        self.assertEqual(result["old_losses"], 0)
        self.assertEqual(result["jointly_delivered"], 0)

    def test_both_price_directions_and_other_losses(self):
        study = [
            {"facts": [(0, 1, 22)], "left": [(1, 1, 34), (0, 1, 24)], "right": [(0, 0, 22)] * 2},
            {"facts": [(1, 1, 34)], "left": [(0, 1, 22), (0, 1, 26)], "right": [(1, 1, 34)] * 2},
        ]
        result = REVIEW["ledger"](study)
        self.assertEqual(REVIEW["cell"](study, REVIEW["costly_old"]), (1, 0, 0, 0))
        self.assertEqual(result["other_excess"], 2)
        self.assertEqual(result["reverse_losses"], 2)
        self.assertEqual(result["reverse_excess"], 20)
        self.assertEqual(result["old_excess"], 12)
        self.assertEqual(result["jointly_delivered"], 6)
        self.assertEqual(result["note_failed_work"], 44)

    def test_closed_job_has_one_shared_peer(self):
        job = {"facts": [(1, 1, 22)] * 2, "left": [(1, 1, 22)] * 2, "right": [(1, 1, 22)] * 2}
        with self.assertRaises(ValueError):
            REVIEW["cell"]([job, job], REVIEW["costly_old"])


class OfflineBinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("a" * 64)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "suite"
            cls.report, cls.audit = trial.execute(path, cls.plan, distinguish, list(range(10)) * 8)
            cls.lock = json.loads((path / "locked.json").read_bytes())

    def test_valid_binding_and_slot_drift(self):
        bind = REVIEW["bind"]
        bind(self.plan, self.report, self.lock, self.audit)
        bad = deepcopy(self.audit)
        bad[-1]["request_sha256"] = bad[0]["request_sha256"]
        with self.assertRaises(ValueError):
            bind(self.plan, self.report, self.lock, bad)
        with self.assertRaises(ValueError):
            bind(self.plan, self.report, self.lock, self.audit[:-1] + self.audit[:1])

    def test_equal_notes_cannot_be_substituted(self):
        edited = deepcopy(self.report)
        edited["histories"][1]["note"] = edited["histories"][0]["note"]
        with self.assertRaises(ValueError):
            REVIEW["bind"](self.plan, edited, self.lock, self.audit)


if __name__ == "__main__":
    unittest.main()
