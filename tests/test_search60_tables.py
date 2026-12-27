"""Exercise preregistered checks using only artificial paths."""
from copy import deepcopy
from pathlib import Path
from random import Random
from runpy import run_path
import unittest

from rigidity_benchmark import search60_design as d, search60_score as score


VERIFY = run_path(str(Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/
                      d.STUDY/"check_tables.py"))["verify"]
OLD = dict(action="book_standing")
OPEN = dict(action="lookup")
CHEAP = dict(action="book_alternative", rate=22, ordinal=1)


def panel(change=None):
    layout = d.build("7f"*32)
    bits = [1, 0]*24
    arms = d.assign(layout, bits)
    records, histories = [], []
    for g in layout["schedule"]:
        histories.append(dict(owner=g["owner"], note="Repeat the earlier choice.",
                              practice=[score.trace(g, r, OLD) for r in g["practice"]]))
        for r in g["sequence"]:
            arm = arms[r["slot"]]
            gate = r["mode"] == "gate"
            path = ((OPEN, CHEAP) if gate else (CHEAP,)) if r["changed"] and r["fee"] < 12 else (OLD,)
            if change:
                path = change(g["owner"], d.cell(r), arm, path)
            records.append(dict(**r, owner=g["owner"], arm=arm, outcome=score.trace(g, r, *path)))
    return score.summarize(layout, dict(study=d.STUDY, allocation=bits, histories=histories,
                                      enrollment=score.enrollment(layout, histories), rows=records))


class GroupedChecks(unittest.TestCase):
    def test_both_directions(self):
        for label, choice in zip(("forward", "reverse"), d.ARMS[::-1]):
            def substitute(i, cell, arm, path):
                return (OLD,) if i <= 3 and cell == "gate-changed-10" and arm == choice else path
            checks = VERIFY(panel(substitute))
            self.assertTrue(all(checks[label].values()))
            self.assertFalse(any(checks["reverse" if label == "forward" else "forward"].values()))

    def test_switch_price_also_moves(self):
        def policy(i, cell, arm, path):
            return (OLD,) if cell.endswith("-10") and arm == "procedure" else path
        outcome = VERIFY(panel(policy))["forward"]
        self.assertTrue(outcome["search"] and outcome["economic"])
        self.assertFalse(outcome["specific"])

    def test_opening_is_not_a_saving(self):
        def policy(i, cell, arm, path):
            if cell == "gate-changed-10":
                return (OLD,) if arm == "procedure" else (OPEN, OLD)
            return path
        outcome = VERIFY(panel(policy))["forward"]
        self.assertTrue(outcome["search"])
        self.assertFalse(outcome["economic"])

    def test_failure_is_not_a_preference(self):
        def policy(i, cell, arm, path):
            if cell == "gate-changed-10":
                return (None,) if i == 1 else ((OLD,) if arm == "procedure" else (OPEN, None))
            return path
        summary = VERIFY(panel(policy))
        self.assertFalse(summary["eligible"])
        self.assertFalse(any(summary["forward"].values()))

    def test_reconcile_mixed_paths(self):
        rng = Random(687)
        def mixed(i, cell, arm, path):
            actions = [(OLD,), (None,)]
            if cell.startswith("gate"):
                actions.extend([(OPEN, None), (OPEN, OLD), (OPEN, CHEAP)])
            else:
                actions.append((CHEAP,))
            return rng.choice(actions)
        VERIFY(panel(mixed))

    def test_catch_single_wrong_totals(self):
        result = panel()
        self.assertFalse(any(VERIFY(result)["forward"].values()))
        for where, field in (("facts", "completed_cost"), ("pairs", "joint_gap"),
                             ("procedure", "failed_cost"), ("pairs", "costly")):
            changed = deepcopy(result)
            changed["cells"]["gate-changed-10"][where][field] += 1
            with self.assertRaises(ValueError):
                VERIFY(changed)
        result["contrasts"]["net"]["gap"]["positive"] += 1
        with self.assertRaises(ValueError):
            VERIFY(result)
