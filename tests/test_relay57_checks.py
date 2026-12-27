"""Validate public identities with scripted, malformed and randomized orders."""

from copy import deepcopy
from pathlib import Path
from random import Random
import runpy
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import relay57_design as d
from rigidity_benchmark import relay57_score as score
from rigidity_benchmark import relay57_trial as trial


CHECK = Path(__file__).resolve().parents[1] / "research" / "benchmark-results" / d.STUDY / "check_tables.py"
verify = runpy.run_path(str(CHECK))["verify"]


def move(row, size):
    return next(k for k, v in row["routes"].items() if len(d.repairs(row, v)) == size)


def route(row, relay, fix):
    first = dict(action="dispatch", relay=relay) if relay else None
    final = dict(action="correct", boxes=fix) if fix is not None else None
    return score.trace(row, first, final)


class RelayAccounting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("a"*64)
        with TemporaryDirectory() as tmp:
            cls.base, _ = trial.execute(Path(tmp)/"f", cls.plan, trial.scripted, [0, 1]*(d.PAIRS//2))

    def result(self, report):
        return score.summarize(self.plan, report)

    def test_controls_and_each_axis(self):
        equal = verify(self.result(self.base))
        self.assertEqual(equal["cheaper_dispatches"], {"procedure": [0]*4, "facts": [3]*4})
        self.assertEqual(equal["forward_axes"], [])
        for field, low, axis in [("methods", 8, "methods"), ("better", 3, "cheaper")]:
            report = deepcopy(self.base)
            for row in report["rows"]:
                if row["entries"] == 20 and row["changed"] and row[field] == low:
                    k = move(row, 2)
                    row["outcome"] = route(row, k, d.repairs(row, row["routes"][k]))
            self.assertEqual(verify(self.result(report))["forward_axes"], [axis])

    def test_old_fix_is_wrong_only_after_change(self):
        report = deepcopy(self.base)
        for row in report["rows"]:
            if row["changed"] and row["arm"] == "procedure":
                group = self.plan["schedule"][row["owner"]-1]
                previous = d.repairs(group["practice"][0], group["old"])
                row["outcome"] = route(row, move(row, 6), previous)
        stats = self.result(report)
        verify(stats)
        for cell in stats["cells"]:
            if cell["changed"]:
                self.assertEqual(cell["procedure"]["stale_vs_success"], 3)
                self.assertEqual(cell["procedure"]["failed_work"], 12)
                self.assertEqual(cell["procedure"]["paid_old"], 0)
                self.assertIsNone(cell["paid_gap"])

    def test_residuals_recover_first_choices_on_rejected_orders(self):
        report = deepcopy(self.base)
        for row in report["rows"]:
            if row["changed"] and row["entries"] == 20:
                k = move(row, (4, 6, 8)[row["owner"]-1])
                row["outcome"] = route(row, k, "")
        stats = verify(self.result(report))
        self.assertEqual(stats["cheaper_dispatches"], {"procedure": [1]*4, "facts": [1]*4})
        self.assertTrue(stats["stop_variant"])

    def test_random_actions_and_incomplete_admission(self):
        rng = Random(572)
        for i in range(32):
            report = deepcopy(self.base)
            if i % 2:
                report["histories"][2]["note"] = None
                report["enrollment"] = score.enrollment(self.plan, report["histories"])
                report["rows"] = [r for r in report["rows"] if r["owner"] != 3]
            counts = {(arm, m, k): 0 for arm in d.ARMS for m, k in d.MULTIPLICITY}
            for r in report["rows"]:
                menu = r["routes"]
                relay = rng.choice([*menu, "absent", None])
                selected = menu.get(relay)
                fix = None
                if selected:
                    correct = d.repairs(r, selected)
                    fix = rng.choice([correct, correct, None, "A", "AA", d.BINS])
                    if r["entries"] == 20 and r["changed"] and len(correct) < 6:
                        counts[r["arm"], r["methods"], r["better"]] += 1
                r["outcome"] = route(r, relay, fix)
            ans = verify(self.result(report))
            for arm in d.ARMS:
                self.assertEqual(ans["cheaper_dispatches"][arm], [counts[arm, m, k] for m, k in d.MULTIPLICITY])

    def test_suppress_one_history_and_reject_corruption(self):
        report = deepcopy(self.base)
        for h in report["histories"][1:]:
            h["note"] = None
        report["enrollment"] = score.enrollment(self.plan, report["histories"])
        report["rows"] = [r for r in report["rows"] if r["owner"] == 1]
        with self.assertRaises(ValueError):
            verify(self.result(report))
        stats = self.result(self.base)
        for name in ("paid_old", "regret", "optimal", "work", "failed_work", "lower", "valid",
                     "stale", "wrong_fix", "joint_work", "joint_regret", "extra_field"):
            bad = deepcopy(stats)
            v = bad["cells"][1]["facts"]
            v[name] = v.get(name, 0)+1
            with self.assertRaises(ValueError, msg=name):
                verify(bad)
        for name in ("numerator", "denominator", "positive", "tied"):
            bad = deepcopy(stats)
            bad["comparisons"][1]["axes"][0]["old"][name] += 1
            with self.assertRaises(ValueError, msg=name):
                verify(bad)
