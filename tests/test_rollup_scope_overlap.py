"""Constructed three-label records, with no access to observations."""
from copy import deepcopy
from unittest import TestCase

from research.rollup_scope_overlap import possible_histograms, count, check
from research.rollup_scope_public import decode
from tests.test_rollup_scope_release import fixture
from rigidity_benchmark import openness47_design as geometry
from rigidity_benchmark import rollup_scope_pairs as scores
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan


def policy(i, price, arm, label):
    if price == "stable":
        return "reject" if arm == "facts" and i == 0 else "old"
    if i == 1 and arm == "awm_rule":
        return "absent"
    if i == 2 and arm == "facts" and label == "method":
        return "old"
    return "old" if arm == "procedure" and i < 4 else "other"


class OverlapTest(TestCase):
    def test_non_identification(self):
        self.assertEqual(possible_histograms(4, (2, 2, 2), (1, 1, 1)),
                         [[1, 0, 3, 0], [0, 3, 0, 1]])

    def test_inconsistent(self):
        with self.assertRaises(ValueError):
            possible_histograms(6, (1, 2, 3), (1, 1, 0))

    def test_six_submissions_required(self):
        science = decode(fixture(policy), synthetic=True)["data"]["summary"]
        rows = []
        for i, g in enumerate(replica()["schedule"]):
            for p, changed in scores.PRICES.items():
                task = geometry.task(g, item=dict(width=2, changed=changed))
                for a in scores.MATERIALS:
                    for t in scores.LABELS:
                        route = policy(i, p, a, t)
                        z = {"old": geometry.A, "other": geometry.B, "reject": "0000000"}
                        bits = None if route == "absent" else geometry.display(z[route], g["names"])
                        result = execute_plan(task, bits, "invalid" if bits is None else "submitted")
                        rows.append(dict(owner=i+1, cell=[p, t], arm=a, result=result))
        got = count(list(reversed(rows)), science)
        self.assertEqual(got, dict(expensive=[28, 0, 0, 4], matched=[2, 0, 0, 30],
                                   only_procedure=[30, 0, 1, 1]))
        self.assertEqual(check(got, science), [[28, 0, 0, 4]])
        for key in got:
            bad = deepcopy(got)
            bad[key] = [0, 0, 0, 32]
            with self.assertRaises(ValueError):
                check(bad, science)
        with self.assertRaises(ValueError):
            count(rows[:-1] + rows[0:1], science)
