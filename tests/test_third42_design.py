"""Freeze the arms, accounting and exact direction before any model sees a new task."""
from collections import Counter, defaultdict
from itertools import product
import json
import unittest

from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.third_view import ALL, BRIDGE
from rigidity_benchmark.third_view_control import exact, signed_loss
from rigidity_benchmark.third42_design import (
    DRAWS, allowed_slots, assignment, check_plan, lessons, plan,
)


class Comparison(unittest.TestCase):
    def test_full_roster(self):
        roster = json.loads(json.dumps(plan()))
        slots = allowed_slots(roster)
        self.assertEqual(Counter(s["phase"] for s in slots.values()),
                         {"acquisition": 24, "evaluation": 160})
        self.assertEqual(set(s["model"] for s in slots.values()), {"gemini-3.5-flash-lite"})
        self.assertEqual((roster["cap"], roster["attempt_cap"]), (184, 200))
        self.assertEqual(len(set(s for h in lessons() for s in h.seeds)), 16)
        self.assertEqual(len({p["heldout"] for p in roster["schedule"]}), 2)
        for panel in roster["schedule"]:
            names = {tuple(aliases(k+37, 1)[METHODS[0]] for k in lessons()[i-1].seeds)
                     for i in panel["sources"]}
            self.assertEqual(len(names), 1)
            self.assertFalse(set(next(iter(names))) & set(aliases(panel["menu_seed"], 4).values()))

    def test_scene_balance(self):
        scenes = defaultdict(list)
        coverage = Counter()
        for p, group in enumerate(plan()["schedule"]):
            self.assertEqual(len(group["sequence"]), 80)
            for row in group["sequence"]:
                self.assertEqual(row["scene"], p*32 + row["target"]*4 + row["width"]-1)
                scenes[row["scene"]].append(row)
                if row["arm"] == "off":
                    self.assertIsNone(row["writer"])
                    self.assertIsNone(row["source_order"])
                    continue
                author = row["writer"]
                self.assertIn(author, group["sources"])
                goal = (PAIRS + BRIDGE)[row["target"]]
                old = lessons()[author-1].orders
                self.assertEqual(PAIRS.index(old), row["source_order"])
                changed = [i for i in range(2) if goal[i] != old[i]]
                if row["changed"]:
                    self.assertEqual(changed, [goal.index(ALL)])
                    self.assertEqual(row["arm"], "uniform" if old[0] == old[1] else "mixed")
                else:
                    self.assertEqual(changed, [])
                    self.assertEqual(row["arm"], "matched")
                coverage[author, row["width"], tuple(changed)] += 1
        self.assertEqual(set(scenes), set(range(64)))
        for i, rows in scenes.items():
            labels = ["off", "uniform", "mixed"] if i % 32 >= 16 else ["off", "matched"]
            self.assertCountEqual([r["arm"] for r in rows], labels)
            self.assertEqual([r["position"] for r in rows], list(range(1, len(labels)+1)))
            for key in ("target", "window", "width", "rotation"):
                self.assertEqual(len({r[key] for r in rows}), 1)
        self.assertEqual(coverage, Counter(product(range(1, 9), range(1, 5), [(), (0,), (1,)])))

    def test_exchange_per_changed_scene(self):
        for off in range(3):
            original = assignment(True, off, 0)
            swap = assignment(True, off, 1)
            self.assertEqual(original.index("off"), off)
            self.assertEqual(swap.index("off"), off)
            self.assertEqual(original.index("mixed"), swap.index("uniform"))
            self.assertEqual(original.index("uniform"), swap.index("mixed"))
        for off in range(2):
            self.assertEqual(assignment(False, off, 0).index("off"), off)
        for bad in ((False, 2, 0), (False, 0, 1), (True, 1, 2), (True, True, 0)):
            with self.assertRaises(ValueError):
                assignment(*bad)

    def test_plan_drift(self):
        roster = plan()
        roster["draws"]["changed_off"][0] += 1
        self.assertNotEqual(roster["draws"], DRAWS)
        with self.assertRaises(ValueError):
            check_plan(roster)
        roster = plan()
        roster["schedule"][0]["sequence"][0]["arm"] = "unassigned"
        with self.assertRaises(ValueError):
            allowed_slots(roster)

    def test_control_gate_and_resolution(self):
        goal = BRIDGE[0]
        self.assertEqual(signed_loss(goal, None, None, goal), 0)
        self.assertEqual(signed_loss(goal, goal, None, goal), 1)
        self.assertEqual(signed_loss(goal, goal, goal, None), -1)
        for n in (16, 32):
            self.assertEqual(exact([1]*5 + [0]*(n-5))["two_sided_p"], 0.0625)
            self.assertEqual(exact([1]*6 + [0]*(n-6))["two_sided_p"], 0.03125)
            self.assertEqual(exact([0]*n)["two_sided_p"], 1)
