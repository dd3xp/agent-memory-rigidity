from copy import deepcopy
from unittest import TestCase

from rigidity_benchmark import openness47_design as h
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.rollup_relabel import PANELS, presentation, qualify_all, relabel, signature


class RelabelingTest(TestCase):
    def test_preserves_all_costs_and_outcomes_not_just_optima(self):
        self.assertEqual(qualify_all(), dict(sheets=32, presentations=1024, evaluated_plans=131072,
                                            single_solution_presentations=256,
                                            multi_solution_presentations=768))

    def test_involutions_commute_and_leave_history_untouched(self):
        g = replica()["schedule"][0]
        before = deepcopy(g)
        job = h.task(g, item=dict(width=8, changed=True))
        original = deepcopy(job)
        self.assertEqual(relabel(relabel(g["names"])), g["names"])
        for n, p in PANELS:
            cell = presentation(g, job, n, p)
            view = "".join(s["stream"] for s in cell["streams"])
            self.assertEqual(view == g["view"], n == p)
            again = dict(g, view=view)
            self.assertEqual(presentation(again, cell, n, p), job)
            renamed = presentation(g, job, n, 0)
            new_view = "".join(s["stream"] for s in renamed["streams"])
            self.assertEqual(presentation(dict(g, view=new_view), renamed, 0, p), cell)
        self.assertEqual((g, job), (before, original))

    def test_different_policies_agree_on_unmodified_panel(self):
        axes = {(0, 0): "invariant", (0, 1): "position", (1, 0): "name", (1, 1): "interaction"}
        for (a, b), axis in axes.items():
            outcomes = {(n, p): (-1)**(a*n + b*p) for n, p in PANELS}
            self.assertEqual(outcomes[0, 0], 1)
            self.assertEqual(signature(outcomes), {k: 4*int(k == axis) for k in axes.values()})
        with self.assertRaises(ValueError):
            signature({(0, 0): 1})
