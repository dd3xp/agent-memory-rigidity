from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import amount51_design as d
from rigidity_benchmark import amount51_transitions as flow
from rigidity_benchmark import amount51_trial as trial


def pair(p, f):
    def result(value):
        return dict(exact=value != "M", delivered=isinstance(value, int), old=value == 74, price=value)
    return dict(procedure=result(p), facts=result(f))


class TransitionTests(unittest.TestCase):
    def test_all_two_task_transitions(self):
        for r, s, t, u in product(range(3), repeat=4):
            v = flow.transitions([(r, s), (t, u)])
            self.assertEqual(v["gained"]-v["lost"], (s == 2)+(u == 2)-(r == 2)-(t == 2))
            self.assertEqual(v["gained"]-v["lost"], v["net_amount_boundary"]+v["net_volume_boundary"])
            self.assertEqual(v["neither"]+v["common"]+v["gained"]+v["lost"], 2)

    def test_every_pair_at_both_prices(self):
        cases = ("M", "V", 62, 68, 74)
        for a, b, p, f in product(cases, repeat=4):
            stable = pair(a, b)
            for arm in stable.values():
                arm["old"] = arm["price"] == 62
            changed = pair(p, f)
            name, gap, both = flow.delivered_comparison(stable, changed)
            self.assertEqual(both, a == b == 62)
            if "M" in (p, f) or "V" in (p, f):
                self.assertEqual(flow.state(changed), int("M" not in (p, f)))
                self.assertIsNone(gap)
                self.assertEqual(name, "unpaired")
            else:
                self.assertEqual(flow.state(changed), 2)
                self.assertEqual(gap, p-f)
                self.assertEqual(name == "costly_old", p == 74 and p != f)
                self.assertEqual(name == "reverse_costly_old", f == 74 and p != f)

    def test_whole_panel(self):
        plan = d.build("9"*64)
        with TemporaryDirectory() as tmp:
            data, _ = trial.execute(Path(tmp)/"suite", plan, trial.scripted, [0, 1]*24)
        scores = trial.summarize(plan, data)
        result = flow.analyze(plan, data, scores)
        for r in result["transitions"]:
            self.assertEqual(r["common"], 12)
        for r in result["price_splits"]:
            self.assertEqual(r["costs"]["costly_old"], dict(n=12, paid_gap=144, same_origin=12))
        with self.assertRaises(ValueError):
            flow.analyze(plan, data, dict(scores, pairs=49))

    def test_bad_input(self):
        for rows in ([], [(0, 3)], [(-1, 0)]):
            with self.assertRaises(ValueError):
                flow.transitions(rows)
