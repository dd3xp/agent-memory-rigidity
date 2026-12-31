"""The shortcut must work from the visible assignment, with no access to arm labels."""
from copy import deepcopy
import unittest

from research import matrix_shortcuts as cues
from rigidity_benchmark import continuity76_design as design


class QuoteAccess(dict):
    def __init__(self, values):
        super().__init__(values)
        self.reads = []

    def __getitem__(self, key):
        self.reads.append(key)
        return super().__getitem__(key)


class MatrixCues(unittest.TestCase):
    def test_visible_jobs_only_and_single_price(self):
        for domain in design.FIELDS:
            total = 0
            for i in range(1, 9):
                family = design.make_family(domain, "disposable-matrix-continuity-fixtures-v1", i)
                practice = family["practice"][::-1]
                for pair in family["tests"].values():
                    for job in pair:
                        fees = QuoteAccess(cues.quotes(domain, job))
                        guess = cues.choose(domain, practice, fees)
                        self.assertEqual(len(fees.reads), 1)
                        receipt = cues.audit(domain, practice, job)
                        self.assertEqual(receipt["relative_middle"], 1)
                        self.assertIn(guess, (family["a"], family["b"]))
                        total += receipt["first_fee"]
            self.assertEqual(total, 32)

    def test_change_other_fees_breaks_the_shortcut(self):
        # An arbitrary price increase outside the middle can reverse the true winner.
        for domain, field in design.FIELDS.items():
            f = design.make_family(domain, "disposable-matrix-continuity-fixtures-v1", 1)
            job = deepcopy(f["tests"]["late_fixed"][1])
            practice = f["practice"]
            _, plans, _, rival = cues.options(domain, practice, cues.quotes(domain, job))
            self.assertEqual(cues.choose(domain, practice, cues.quotes(domain, job)), rival)
            for row in job[field]:
                if tuple(row[:2]) == plans[rival][0]:
                    row[2] += 13
            self.assertEqual(cues.choose(domain, practice, cues.quotes(domain, job)), rival)
            self.assertEqual(cues.audit(domain, practice, job)["relative_middle"], 0)
