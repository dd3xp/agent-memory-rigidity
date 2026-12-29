"""Check v64 controls using selected sets, direct menu counts and graph traversal."""
from collections import Counter
from fractions import Fraction
from itertools import combinations, permutations
import json
from math import comb
from pathlib import Path
from unittest import TestCase

from research.paper import distance_controls as study

OLD = frozenset((0, 1, 5))
ROWS = tuple(range(7))
TRIPLES = tuple(map(frozenset, combinations(ROWS, 3)))


def by_volume(group, width):
    vol = group["volumes"][study.jobs.WIDTHS.index(width)]
    target = sum(group["amounts"][i] for i in OLD)
    return [x for x in TRIPLES if abs(sum(vol[i] for i in x)-44) <= 1 and
            sum(group["amounts"][i] for i in x) == target]


def fees(table):
    # Different implementation from bill(): start with seven zero choices.
    base = sum(a for a, b in table)
    return {s: base + sum(table[i][1]-table[i][0] for i in s) for s in TRIPLES}


def shortest(legal, price):
    frontier, visited = {OLD}, set()
    winner = min(legal, key=price.get)
    steps = 0
    while frontier:
        if winner in frontier:
            return steps
        visited |= frontier
        frontier = {y for x in frontier for y in legal if y not in visited and
                    len(x-y) == 1 and price[y] < price[x]}
        steps += 1
    return None


class DistanceControlTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = study.calculate()
        cls.control = cls.report["synthetic"]
        cls.groups = study.design.replica()["schedule"]

    def test_snapshot(self):
        path = Path(study.__file__).with_name("distance-controls.json")
        self.assertEqual(json.loads(path.read_bytes()), self.report)
        self.assertEqual(self.report["ordinary_jobs"], 128)

    def test_replacement_candidates_without_price_or_id(self):
        for s in TRIPLES:
            bits = "".join(str(int(i in s)) for i in ROWS)
            want = {x for x in TRIPLES if not x & s}
            actual = {frozenset(i for i in ROWS if b[i] == "1") for b in study.disjoint(bits)}
            self.assertEqual(actual, want)
            self.assertEqual(len(actual), 4)

    def test_invalid_and_cheap_drafts_untouched(self):
        job = study.jobs.task(self.groups[0], item={"changed": True, "width": 16})
        self.assertEqual(study.revise(job, "0000000"), ("0000000", None, 0))
        job["streams"].sort(key=lambda x: x["stream"])
        legal = study.jobs.feasible(job)
        x = min(legal, key=legal.get)
        self.assertEqual(study.revise(job, x), (x, 22, 0))
        old = max(legal, key=legal.get)
        self.assertEqual(study.revise(job, old), (x, 22, 4))

    def test_random_checks_directly_without_replacement(self):
        p = fees(study.ORIGINAL)
        for width in (1, 2, 8, 16):
            good = by_volume(self.groups[0], width)
            costs = [p[s] if s in good else 34 for s in TRIPLES if s != OLD]
            savings = Counter(34 - min(c) for c in combinations(costs, 4))
            self.assertEqual(savings.total(), comb(34, 4))
            if width > 1:
                self.assertEqual(Fraction(savings[12], savings.total()), Fraction(2, 17))
            self.assertEqual(study.uniform_saving([p[x] for x in good]),
                             Fraction(sum(x*n for x, n in savings.items()), savings.total()))

    def test_accepted_bills_only(self):
        stats = self.report["ordinary_fees"]
        f, p = stats["3.5"]["facts"], stats["3.5"]["procedure"]
        self.assertEqual((p["delivered"], f["delivered"]), (127, 125))
        self.assertEqual((p["forced_bills"], p["avoidable_bills"]), (31, 18))
        self.assertEqual(p["edited"], 96*22 + 31*34 + 28)
        self.assertEqual(f["edited"], 93*22 + 24 + 24 + 26 + 31*34 + 32)
        self.assertEqual(f["paid"]-f["edited"], 12)
        self.assertEqual(stats["3.1"]["procedure"]["missing"], 1)
        self.assertTrue(all(x["paid"] == x["edited"] for x in stats["3.1"].values()))

    def test_fixed_swap_changes_the_paths(self):
        before = fees(study.ORIGINAL)
        table = list(study.ORIGINAL)
        table[4], table[6] = table[6], table[4]
        after = fees(table)
        found = Counter()
        for g in self.groups:
            legal = by_volume(g, 8)
            if Counter(map(before.get, legal)) != Counter(map(after.get, legal)):
                continue
            # The opposite price is paired with every changed price.
            self.assertEqual(Counter((56-before[x], before[x]) for x in legal),
                             Counter((56-after[x], after[x]) for x in legal))
            self.assertEqual(before[OLD], after[OLD])
            self.assertEqual(min(after[x] for x in legal if x.isdisjoint(OLD)), 24)
            self.assertEqual(min(after[x] for x in legal if len(x-OLD) == 1), 26)
            found[shortest(legal, before), shortest(legal, after)] += 1
        self.assertEqual(found, Counter({(4, 2): 4, (None, 2): 4}))
        self.assertEqual(self.control["best_single_swap"]["jobs"], found.total())
        self.assertEqual(self.control["swapped_rows_one_based"], [5, 7])

    def test_exhaustive_permutations_without_menu_prefilter(self):
        tables = [fees(m) for m in set(permutations(study.ORIGINAL))]
        self.assertEqual(len(tables), 420)
        reference = fees(study.ORIGINAL)
        global_ok = set(range(len(tables)))
        support = Counter()
        for w in (2, 8, 16):
            moved = pairs = 0
            for g in self.groups:
                legal = by_volume(g, w)
                old_hist = sorted(map(reference.get, legal))
                keep = {i for i, t in enumerate(tables)
                        if sorted(map(t.get, legal)) == old_hist and t[OLD] == 34}
                global_ok &= keep
                changed = [i for i in keep if len(OLD-min(legal, key=tables[i].get)) != 3]
                if changed:
                    moved += 1
                    support.update(changed)
                pairs += len(keep)
            panel = self.control["widths"][str(w)]
            self.assertEqual((pairs, moved), (panel["job_menu_pairs"], panel["movable"]))
        self.assertEqual(len(global_ok), self.control["common_to_all"])
        self.assertEqual(sorted(support.values(), reverse=True), [8, 3, 2, 1, 1])
