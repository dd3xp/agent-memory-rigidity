"""Synthetic acquisition and independent enumeration. No provider calls."""
from copy import deepcopy
from itertools import product
import unittest

from rigidity_benchmark import distant49_design as prior
from rigidity_benchmark import distant49_trial as trial
from rigidity_benchmark import transfer50_design as design


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = prior.build("17" * 32)
        groups = cls.plan["schedule"]
        cls.bits = [1, 0, 0, 1] * 48
        cls.history = [trial.acquire(g, trial.scripted)[0] for g in groups[:9]]
        for h in cls.history[-3:]:
            h["note"] = None
        cls.seen = [slot for g, n in zip(groups, [3]*9+[2, 2, 1])
                    for slot in g["acquisition"][:n]]
        cls.calls, cls.pin = design.lock(cls.plan, cls.history, cls.bits, cls.seen)

    def test_schedule(self):
        self.assertTrue(set(self.seen).isdisjoint(self.calls))
        expected = [s["slot"] for g in self.plan["schedule"][:6] for s in g["sequence"]]
        self.assertEqual(list(self.calls), expected)
        self.assertEqual((len(self.calls), self.pin["jobs"]), (96, 48))
        self.assertEqual(design.ATTEMPT_CAP, 120)
        self.assertLessEqual(max(len(req.wire_bytes()) for req in self.calls.values()), 32768)

    def test_new_draw_or_replayed_slot_rejected(self):
        with self.assertRaises(ValueError):
            design.bounds(self.plan, self.pin, [0]*192, {})
        for bad in [self.seen[:-1], self.seen[:-1]+[next(iter(self.calls))],
                    self.seen[:-1]+self.seen[:1],
                    self.seen[:-1]+[self.plan["schedule"][11]["acquisition"][1]]]:
            with self.assertRaises(ValueError):
                design.lock(self.plan, self.history, self.bits, bad)

    def test_history_exclusion_is_locked(self):
        with self.assertRaises(ValueError):
            design.lock(self.plan, self.history[:-1], self.bits, self.seen)
        changed = deepcopy(self.history)
        changed[0]["note"] = None
        with self.assertRaises(ValueError):
            design.lock(self.plan, changed, self.bits, self.seen)

    def estimate(self, prefix):
        return design.bounds(self.plan, self.pin, self.bits, prefix)

    def test_ranges_when_nothing_returned(self):
        result = self.estimate({})
        self.assertEqual(result["stable"]["slope"], [-0.8, 0.8])
        self.assertEqual(result["difference"]["slope"], [-1.6, 1.6])
        self.assertEqual(result["changed"]["adjacent"], [[-2, 2]]*3)

    def test_identity_and_prefix(self):
        a, b = list(self.calls)[:2]
        for bad in ({a: 0}, {a: None}, {b: True}, {b: False, a: True}):
            with self.assertRaises(ValueError):
                self.estimate(bad)
        broken = deepcopy(self.pin)
        broken["order"].reverse()
        with self.assertRaises(ValueError):
            design.bounds(self.plan, broken, self.bits, {})

    def test_tight_missing_bounds_independent_completions(self):
        seq = list(self.calls)
        arms = prior.assign(self.plan, self.bits)
        slots = prior.allowed_slots(self.plan)
        start = {s: i % 3 == 0 for i, s in enumerate(seq[:-7])}
        result = self.estimate(start)
        answers = []
        for ending in product((False, True), repeat=7):
            raw = dict(start)
            raw.update(zip(seq[-7:], ending, strict=True))
            table = {}
            for s, old in raw.items():
                c = slots[s]
                key = c["width"], c["changed"]
                table[key] = table.get(key, 0) + int(old)*(1 if arms[s] == "procedure" else -1)
            def slope(changed):
                a, b, c, d = [table[w, changed] for w in prior.WIDTHS]
                return 3*(d-a)+c-b
            answers.append((slope(False), slope(True), slope(True)-slope(False)))
        for i, k in enumerate(("stable", "changed", "difference")):
            estimates = [a[i]/60 for a in answers]
            self.assertEqual(result[k]["slope"], [min(estimates), max(estimates)])
            expected = answers[-1][i]/60
            self.assertEqual(self.estimate(raw)[k]["slope"], [expected, expected])
