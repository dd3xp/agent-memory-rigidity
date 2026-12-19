import unittest

from rigidity_benchmark.post_catalog_margins import paired_margins


def path(kind, late=False):
    return {"class": kind, "immediate": int(kind.endswith("_published")),
            "exact": int(late or kind.endswith("_published")), "no_operation": kind == "no_operation",
            "workspace": "w2", "wrong": int(kind.startswith("wrong"))}


def row(h, level, x, y):
    return dict(cohort=h, world="changed", level=level, matched=True, first_slot=level,
                facts=x, procedure=y)


class AccountingTest(unittest.TestCase):
    def test_unequal_support_and_late_publications(self):
        immediate = path("correct_published")
        rows = [row(1, 1, immediate, path("wrong_unfinished", True)),
                row(2, 1, path("no_operation"), immediate),
                row(2, 2, path("correct_unfinished", True), path("wrong_unfinished"))]
        out = paired_margins(rows, 2)
        self.assertEqual(out["net_counts"]["immediate"], 0)
        self.assertEqual(out["history_mean"]["immediate"], -.25)
        self.assertEqual(out["history_mean"]["exact"], 0)
        self.assertEqual(out["history_mean"]["wrong_unfinished"], -.5)
        self.assertEqual(out["history_mean"]["read_only"], .25)
        self.assertEqual(out["discordance"]["wrong_unfinished"]["facts_only_immediate"]["later_success"], 1)
        self.assertEqual(out["operation_facts_to_note"]["correct"]["wrong"], 2)
        self.assertEqual(len(out["cells"]), 2)

    def test_absence_of_support_and_within_batch_fix(self):
        self.assertIsNone(paired_margins([], 0)["history_mean"]["exact"])
        a = path("no_operation") | {"workspace": None}
        out = paired_margins([row(1, 1, a, path("wrong_published"))], 1)
        self.assertEqual(out["net_counts"]["no_read_or_operation"], 1)
        self.assertEqual(out["cells"][0]["wrong_first_on_immediate_path"], 1)
