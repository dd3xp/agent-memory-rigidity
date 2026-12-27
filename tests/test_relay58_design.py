"""Check the actual states by executing moves on twelve independent switches."""

from collections import Counter
from copy import deepcopy
import unittest

from rigidity_benchmark import relay58_design as d


def mask(letters):
    return sum(1 << d.BINS.index(ch) for ch in letters)


class BalancedRelays(unittest.TestCase):
    def setUp(self):
        self.plan = d.build("b"*64)

    def test_distinct_states(self):
        q = d.qualification(self.plan)
        self.assertEqual((q["open_labeled_paths"], q["open_repair_states"]), (1504, 896))
        self.assertEqual((q["possible_calls"], q["heldout_pairs"]), (164, 40))
        for g in self.plan["schedule"]:
            for job in g["sequence"][::2]:
                origin, target = mask(job["initial"]), mask(job["target"])
                work = {}
                for code, route in job["routes"].items():
                    current = origin ^ mask(route)
                    self.assertEqual(mask(d.material(job, code)["current_right"]), current)
                    valid = [f for f in range(4096) if f ^ current == target]
                    self.assertEqual(valid, [mask(d.repairs(job, route))])
                    self.assertEqual((target & ~current).bit_count(), (current & ~target).bit_count())
                    work[current] = valid[0].bit_count()
                self.assertEqual(len(work), job["methods"])
                self.assertEqual(work[origin ^ mask(g["old"])], 4)
                expected = job["better"] if job["changed"] else 0
                self.assertEqual(sum(x == 2 for x in work.values()), expected)
                self.assertEqual(sum(x == 6 for x in work.values()), len(work) - 1 - expected)

    def test_swapped_targets(self):
        gs = self.plan["schedule"]
        for a, b in zip(gs[::2], gs[1::2], strict=True):
            self.assertEqual((a["block"], a["old"]), (b["block"], b["old"]))
            for g in a, b:
                self.assertEqual(len({r["initial"] for r in g["practice"]+g["sequence"]}), 3)
                self.assertTrue(all(len(r["target"]) == 6 for r in g["practice"]))
            twin = {d.key(r): r for r in b["sequence"]}
            for r in a["sequence"]:
                n, k, e, change = d.key(r)
                other = twin[n, k, e, not change]
                self.assertEqual((r["initial"], r["target"]), (other["initial"], other["target"]))
                if r["assigned"]:
                    self.assertEqual(d.material(r, next(iter(r["routes"]))),
                                     d.material(other, next(iter(other["routes"]))))

    def test_opportunity_and_label_controls(self):
        for g in self.plan["schedule"]:
            grouped = {d.key(r): r for r in g["sequence"]}
            endpoints = {}
            for n in (16, 40):
                for k in (1, 8):
                    r = grouped[n, k, 47, True]
                    costs = {i: len(d.repairs(r, v)) for i, v in r["routes"].items()}
                    self.assertEqual(costs, endpoints.setdefault("profile", costs))
                    self.assertEqual(set(r["routes"].values()) & set(g["practice"][1]["routes"].values()),
                                     {g["old"]})
                    frequency = Counter(Counter(r["routes"].values()).values())
                    self.assertEqual(frequency, {8: 1, 1: 9, 5: 6} if n == 16 else {8: 1, 1: 39})
                    best = {i: v for i, v in r["routes"].items() if costs[i] == 2}
                    self.assertEqual(best, endpoints.setdefault(k, best))
                    self.assertEqual(len(best), 8)
                    self.assertEqual(len(set(best.values())), k)

    def test_seeds_and_allocation_checks(self):
        for seed in ("0"*64, "9"*64, "e"*64):
            d.qualification(d.build(seed))
        for bits in ([0]*39, [0]*41, [True]*40):
            with self.assertRaises(ValueError):
                d.assign(self.plan, bits)
        dirty = deepcopy(self.plan)
        dirty["schedule"][0]["sequence"][0]["target"] = ""
        with self.assertRaises(ValueError):
            d.allowed_slots(dirty)
