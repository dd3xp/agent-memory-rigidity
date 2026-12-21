from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark.checklist_costs import TOKENS, contrast, identical, spent, summaries


def receipt(values):
    return dict(physical_attempts=[dict(usage=dict(reasoning_tokens=x)) for x in values])


class MatchedCost(TestCase):
    def test_failure_attempt_is_included_or_unknown(self):
        self.assertEqual(spent(receipt([4, 8]), "reasoning_tokens"), 12)
        self.assertIsNone(spent(receipt([None, 8]), "reasoning_tokens"))
        self.assertEqual(spent(receipt([0]), "reasoning_tokens"), 0)
        self.assertIsNone(spent(receipt([]), "reasoning_tokens"))

    def test_no_pair_is_not_zero(self):
        for field in TOKENS:
            self.assertIsNone(summaries([])[field]["total_difference"])
        cells = [{k: dict(plain=a, checklist=b) for k in TOKENS}
                 for a, b in ((100, 4), (1, 1), (1, 3), (None, 12))]
        r = summaries(cells)["reasoning_tokens"]
        self.assertEqual((r["complete"], r["unknown_pairs"]), (3, 1))
        self.assertEqual((r["plain"], r["checklist"], r["median_difference"]), (102, 8, 0))
        self.assertEqual((r["fewer"], r["tied"], r["more"]), (1, 1, 1))

    def test_identical_route_requires_arguments_and_execution(self):
        a = dict(commands=["a", "b"], outcome=dict(delivered=True, path=[1, 2], work=2))
        b = deepcopy(a)
        self.assertTrue(identical(a, b))
        self.assertFalse(identical(a, dict(b, commands=["b", "a"])))
        for change in (dict(delivered=False), dict(path=[1, 3]), dict(work=3)):
            self.assertFalse(identical(a, dict(b, outcome=dict(b["outcome"], **change))))

    def test_require_both_goals_every_history(self):
        rows = [dict(writer=i//2+1, changed=bool(i%2), width=i%4+1, block=i//8+1,
                     checklist_first=bool(i%3), identical=i%2 == 1, both_delivered=True,
                     work_difference=0, **{k: dict(plain=3, checklist=2) for k in TOKENS})
                for i in range(32)]
        result = contrast(rows)
        self.assertEqual(result["leave_panel_out_reasoning"], [-24]*4)
        self.assertEqual(result["identical_path"]["pairs"], 16)
        with self.assertRaises(ValueError):
            contrast(rows[:-1]+[rows[0]])
        rows[1]["work_difference"] = 1
        with self.assertRaises(ValueError):
            contrast(rows)
