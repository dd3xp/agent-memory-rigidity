"""All panels here are deterministic fixtures. No recorded model decisions."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import timing61_bill as bill
from rigidity_benchmark import timing61_both as both
from rigidity_benchmark import timing61_score as score
from rigidity_benchmark import timing61_trial as trial


def matrices(low, high):
    return {str(k): dict(labels=bill.labels_for("assigned"), counts=both.grid(x))
            for k, x in zip(bill.D, (low, high), strict=True)}


def signed(values, missing=0):
    return dict(choices=score.signs(values), incomplete_choices=missing)


def fake():
    plan = trial.d.build("34"*32)
    with TemporaryDirectory() as tmp:
        report, _ = trial.execute(Path(tmp)/"cases", plan, trial.scripted, [0, 1]*16)
    return plan, report


def evaluate(plan, report):
    primary = score.summarize(plan, report)
    margin = bill.aggregate(plan, report, primary)
    return both.aggregate(plan, report, primary, margin), margin, primary


class TwoPriceTest(unittest.TestCase):
    def test_same_totals_allow_opposite_differences(self):
        choices = matrices([(0, 0), (1, 1)], [(0, 1), (1, 0)])
        self.assertEqual(both.possible("assigned", choices, signed([1, -1])),
                         [(0, 1, 0), (1, 0, 0)])
        with self.assertRaises(ValueError):
            both.possible("assigned", choices, signed([0, 0]))

    def test_small_exhaustive_support(self):
        # Build the truth by listing all labelled two-history panels first.
        panels = {}
        for a, b, c, d in product(product(range(2), repeat=2), repeat=4):
            delta = tuple(sorted(y-x+v-u for (x, y), (u, v) in ((a, c), (b, d))))
            key = tuple(sorted((a, b))), tuple(sorted((c, d))), delta
            ok = [((i == 0 and k == 1), (j == 0 and l == 1))
                  for (i, j), (k, l) in ((a, c), (b, d))]
            counts = tuple(ok.count(q) for q in ((True, False), (False, True), (True, True)))
            panels.setdefault(key, set()).add(counts)
        for (low, high, delta), values in panels.items():
            self.assertEqual(both.possible("assigned", matrices(low, high), signed(list(delta))),
                             sorted(values))

    def test_missing_is_not_a_tie(self):
        case = matrices([(0, 2), (0, 0)], [(1, 1), (1, 1)])
        self.assertEqual(both.possible("assigned", case, signed([0], 1)), [(0, 0, 1)])
        with self.assertRaises(ValueError):
            both.possible("assigned", case, signed([0, 0]))
        self.assertEqual(both.category((1, 2), "assigned"), both.ABSENT)
        self.assertEqual(both.category((2, 0), "free"), both.NO)

    def test_full_controls_and_tampering(self):
        result, margin, stats = evaluate(*fake())
        self.assertTrue(both.verify(result, margin, stats))
        for field in ("first", "final"):
            self.assertEqual(result["free"][field][both.YES][both.NO], 8)
            self.assertEqual(result["assigned"][field][both.YES][both.NO], 8)
        for key in ("followthrough", "masked", "first", "final"):
            changed = deepcopy(result)
            a = changed["free"][key]
            if key == "masked":
                a["net"].append(1)
            elif key == "followthrough":
                a["facts"][0][0] -= 1
            else:
                a[0][1], a[1][0] = 7, 1
            with self.assertRaises(ValueError):
                both.verify(changed, margin, stats)

    def test_optimal_entry_does_not_imply_optimal_delivery(self):
        plan, report = fake()
        target = next(r for r in report["rows"] if r["start"] == "assigned"
                      and r["arm"] == "facts" and r["lost"] == 4)
        path = target["outcome"]["steps"][:2]
        for tail, expected in (([["finish:0", "finish:0"]], both.NO), ([], both.ABSENT)):
            target["outcome"] = score.trace(target, path+tail)
            result = evaluate(plan, report)[0]["assigned"]
            self.assertEqual(result["first"][both.YES][both.NO], 8)
            self.assertEqual(result["followthrough"]["facts"][both.YES][expected], 1)
            self.assertEqual(result["final"][both.YES][both.NO], 7)

    def test_single_history_not_released(self):
        plan, report = fake()
        for h in report["histories"][1:]:
            h["note"] = None
        report["enrollment"] = score.enrollment(plan, report["histories"])
        report["rows"] = report["rows"][:8]
        self.assertIsNone(evaluate(plan, report)[0])
