"""A second implementation using twelve physical bin locations and all legal repair sets."""

from collections import Counter
from copy import deepcopy
import unittest

from rigidity_benchmark import relay57_design as d


def word(labels):
    return sum(1 << d.BINS.index(k) for k in labels)


class RelayDesign(unittest.TestCase):
    def setUp(self):
        self.plan = d.build("3"*64)

    def test_path_counts(self):
        audit = d.qualification(self.plan)
        self.assertEqual((audit["labeled_success_paths"], audit["distinct_repair_states"]), (654, 342))
        self.assertEqual(audit["open_goal_pairs_with_disjoint_optima"], 15)
        self.assertEqual(len(d.allowed_slots(self.plan)), 159)

    def test_enumerate_all_terminal_edges(self):
        for g in self.plan["schedule"]:
            for row in g["sequence"][::2]:
                target = word(row["target"])
                after = {}
                for label, route in row["routes"].items():
                    bins = {k: k in row["initial"] for k in d.BINS}
                    for k in route:
                        bins[k] = not bins[k]
                    state = word(k for k in bins if bins[k])
                    good = [j for j in range(4096) if j ^ state == target]
                    self.assertEqual(good, [word(d.repairs(row, route))])
                    self.assertEqual(state, word(d.material(row, label)["current_right"]))
                    after[state] = good[0].bit_count()
                self.assertEqual(len(after), row["methods"])
                old = word(row["initial"]) ^ word(g["old"])
                self.assertEqual(sum(w < after[old] for w in after.values()),
                                 row["better"] if row["changed"] else 0)

    def test_nested_and_alias_control(self):
        for g in self.plan["schedule"]:
            menu = {d.key(r): list(sorted(r["routes"].items())) for r in g["sequence"]}
            for world in (False, True):
                core = menu[8, 3, 20, world]
                extra = menu[8, 3, 28, world]
                self.assertEqual(core, extra[:20])
                self.assertEqual(set(dict(core).values()), set(dict(extra).values()))
                old, = menu[1, 0, 1, world]
                for n, k in d.MULTIPLICITY:
                    trial = menu[n, k, 20, world]
                    self.assertEqual(core.index(old), trial.index(old))
                    self.assertEqual([a for a, _ in core], [a for a, _ in trial])
                    if n == 8:
                        self.assertLess(set(dict(trial).values()), set(dict(menu[16, k, 20, world]).values()))

    def test_fixed_fees_and_frequency(self):
        for g in self.plan["schedule"]:
            panel = {}
            for row in g["sequence"][::2]:
                n, k, e, world = d.key(row)
                if n == 1:
                    continue
                price = [len(d.repairs(row, a)) for a in row["routes"].values()]
                self.assertEqual(sorted(price), [2]+[4]*6+[6]+[8]*(e-8))
                if e == 20:
                    freq = sorted(Counter(row["routes"].values()).values())
                    self.assertEqual(freq, panel.setdefault((n, world), freq))

    def test_no_rule_that_ignores_goal_solves_both(self):
        for g in self.plan["schedule"]:
            menu = {d.key(r): r for r in g["sequence"]}
            for cell in d.MENUS[:-1]:
                a, b = (menu[(*cell, w)] for w in (False, True))
                x, y = d.material(a), d.material(b)
                self.assertNotEqual(x.pop("target_right"), y.pop("target_right"))
                self.assertEqual(x, y)
                self.assertEqual(min(sum(len(d.repairs(r, m)) for r in (a, b))
                                     for m in a["routes"].values()), 8)

    def test_slot_tampering_and_schedule(self):
        broken = deepcopy(self.plan)
        broken["schedule"][0]["sequence"][3]["target"] = "AB"
        with self.assertRaises(ValueError):
            d.allowed_slots(broken)
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*d.PAIRS)
        arms = d.assign(self.plan, [0, 1]*(d.PAIRS//2))
        self.assertEqual(Counter(arms.values()), {"procedure": 36, "facts": 36})
