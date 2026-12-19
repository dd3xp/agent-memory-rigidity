from copy import deepcopy
import unittest

from rigidity_benchmark.mirror_margins import RULES, decompose, substitutions
from rigidity_benchmark.mirror_design import CELLS, PHYSICAL, STUDY
from rigidity_benchmark.mirror_score import contrast


def cases():
    rows = []
    for b, l in ((1, 1), (1, 2), (2, 3)):
        for k in CELLS:
            reverse = k[0] != k[1] and b == 1
            facts = dict(order=RULES[k[1]], wrong=0, no_operation=0, exact=1, immediate=1, work=6144,
                         workspace="w2", operation="materialize")
            note = facts | dict(order=RULES[k[0]] if reverse else RULES[k[1]], wrong=int(reverse),
                                immediate=int(not reverse), work=6144+int(reverse)*256)
            facts["class"] = "correct_published"
            note["class"] = "wrong_unfinished" if reverse else facts["class"]
            rows.append(dict(block=b, cohort=2*b-int(k[0] == "A"), learned=k[0], current=k[1], cell=k,
                             world=PHYSICAL[k[1]], gate="eligible", matched=True, level=l, first_slot=20*len(rows), note_available=True,
                             old_exact=2, facts=facts, procedure=note))
    return rows


class MirrorPathsTest(unittest.TestCase):
    def test_substitutions_recover_later_with_unequal_blocks(self):
        rows = cases()
        s = {"study": STUDY, "primary": contrast(rows), "secondary": {"exact": contrast(rows, "exact")}}
        data = decompose(rows, s)
        for k in ("BA", "AB"):
            entry = data["rules"][k]
            self.assertEqual(entry["history_mean"]["immediate"], -.5)
            self.assertEqual(entry["history_mean"]["late"], .5)
            self.assertEqual(entry["history_mean"]["exact"], 0)
            self.assertEqual(len(entry["order_switches"]), 2)
            self.assertTrue(all(r["same_first_workspace"] for r in entry["order_switches"]))
        bad = deepcopy(rows)
        bad[1]["matched"] = False
        with self.assertRaises(ValueError):
            decompose(bad, s)

    def test_reject_wrong_physical_rule_and_separate_no_order(self):
        row = next(r for r in cases() if r["cell"] == "BA")
        row["procedure"]["wrong"] = 0
        with self.assertRaises(ValueError):
            substitutions([row])
        row["procedure"].update(no_operation=1, order=None)
        self.assertEqual(substitutions([row]), [])
