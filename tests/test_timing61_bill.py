"""Cross-checks for the blinded v61 companion analysis. Uses only artificial actions."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import timing61_trial as trial
from rigidity_benchmark import timing61_bill as bill
from rigidity_benchmark import timing61_score as score
from rigidity_benchmark.inspection_timing import Graph
from rigidity_benchmark.rollup43_check import fixture


def price_pair(early, late):
    values = {price: {"facts": {"base": 60, "switches": 0},
                      "procedure": {"base": x[0], "switches": x[1]}}
              for price, x in zip(("4", "10"), (early, late), strict=True)}
    return bill.decomposition(values)


def panel(skip=False):
    plan = trial.d.build("35"*32)
    skip_slots = set()
    if skip:
        for g in plan["schedule"][:7]:
            r = next(r for r in g["sequence"] if r["start"] == "free" and r["lost"] == 4)
            skip_slots.add(r["visits"][-1])

    def act(req):
        if req.slot in skip_slots:
            return fixture(req, "not_available", {})
        return trial.scripted(req)

    with TemporaryDirectory() as tmp:
        report, _ = trial.execute(Path(tmp)/"synthetic", plan, act, [0, 1]*16)
    return plan, report, score.summarize(plan, report)


class BillTest(unittest.TestCase):
    def test_independent_prefix_floors_and_all_completions(self):
        for d in bill.D:
            g = Graph(d)
            seen = set()
            for path in bill.routes():
                for n in range(4):
                    prefix = path[:n]
                    if prefix in seen:
                        continue
                    seen.add(prefix)
                    left, right = (tuple(x[i] for x in prefix) for i in range(2))
                    account = g.account(left, right)
                    done = all(account["delivered"])
                    o = dict(steps=prefix, delivered=done, paid=account["paid"], gaps=account["decision_gaps"])
                    out = bill.audit(o, "free", d)
                    if done:
                        self.assertEqual(out["base"]+out["switches"]*d, sum(account["paid"]))
                    else:
                        self.assertIsNone(out)
                    if prefix[:1] == (bill.OLD,):
                        if done:
                            o["gaps"][0] = 0
                        self.assertEqual(bill.audit(o, "assigned", d), out)
            self.assertEqual(len(seen), 4672+90)
            self.assertEqual(set(bill.floors(d)), seen)

    def test_same_decisions_but_larger_observed_penalty(self):
        a = price_pair((60, 1), (60, 1))
        self.assertEqual(a["raw_change"], 6)
        self.assertEqual(a["price_at_fixed_actions"], [6, 6])
        self.assertEqual(a["average_action_component"], 0)

    def test_different_actions_with_no_price_component(self):
        a = price_pair((60, 0), (68, 0))
        self.assertEqual(a["actions_at_fixed_price"], [8, 8])
        self.assertEqual(a["average_price_component"], 0)

    def test_flat_bills_can_hide_opposing_changes(self):
        a = price_pair((64, 1), (68, 0))
        self.assertEqual(a["bills"], [[8, 14], [8, 8]])
        self.assertEqual(a["raw_change"], 0)
        self.assertEqual(a["average_price_component"], 3)
        self.assertEqual(a["average_action_component"], -3)
        self.assertEqual(a["actions_at_fixed_price"], [0, -6])

    def test_stopped_paths_have_no_imputed_purchase(self):
        o = dict(steps=[bill.OLD, bill.LOOK], paid=[16, 16], delivered=False, gaps=None)
        self.assertIsNone(bill.audit(o, "assigned", 10))
        with self.assertRaises(ValueError):
            bill.audit(o | dict(paid=[0, 0]), "assigned", 10)
        with self.assertRaises(ValueError):
            bill.audit(o | dict(steps=[bill.LOOK, bill.OLD]), "assigned", 10)
        with self.assertRaises(ValueError):
            bill.audit(o | dict(steps=[bill.OLD, bill.SKIP, ("finish:0", "finish:1")]), "free", 4)

    def test_partial_population(self):
        plan, report, stats = panel(skip=True)
        a = bill.aggregate(plan, report, stats)
        self.assertEqual(a["free"]["complete"], 1)
        self.assertNotIn("bills", a["free"])
        self.assertEqual(a["assigned"]["complete"], 8)
        self.assertTrue(bill.verify_table(a, stats))

    def test_budget_and_integrity(self):
        plan, report, stats = panel()
        a = bill.aggregate(plan, report, stats)
        self.assertEqual(a["free"]["bills"], [[64, 64], [64, 64]])
        self.assertEqual(a["assigned"]["bills"], [[32, -16], [0, 0]])
        self.assertEqual(a["free"]["choices"]["4"]["counts"][0][1], 8)
        changed = deepcopy(a)
        changed["assigned"]["average_price_component"] += 1
        with self.assertRaises(ValueError):
            bill.verify_table(changed, stats)
        changed = deepcopy(a)
        changed["free"]["choices"]["4"]["labels"].reverse()
        with self.assertRaises(ValueError):
            bill.verify_table(changed, stats)
        changed = deepcopy(a)
        for totals in changed["free"]["totals"]["4"].values():
            totals["base"] += 1
        with self.assertRaises(ValueError):
            bill.verify_table(changed, stats)
        changed = deepcopy(report)
        changed["rows"][0]["outcome"]["paid"][0] += 1
        with self.assertRaises(ValueError):
            bill.aggregate(plan, changed, stats)
        changed = deepcopy(report)
        changed["allocation"][0] ^= 1
        with self.assertRaises(ValueError):
            bill.aggregate(plan, changed, stats)
