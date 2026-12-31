"""Offline checks for matrix planning. No held-out data or providers."""
from copy import deepcopy
from itertools import product
from math import comb, prod
import json
from pathlib import Path
import unittest

from research import matrix_holdout as h
from research import matrix_planning as p
from rigidity_benchmark import calibration74_design as pilot
from rigidity_benchmark.calibration74_score import sensitivity
from rigidity_benchmark.placement75_design import fingerprint


class Power(unittest.TestCase):
    def test_small_enumeration_with_one_adverse_missing(self):
        # Enumerate every possible assignment, without using a critical-value table.
        probs = {-1: .05, 0: .75, 1: .20}
        for missing in (0, 1):
            expected = 0.
            for states in product(probs, repeat=9-missing):
                pos = states.count(1)
                neg = states.count(-1) + missing
                total = pos + neg
                mass = sum(comb(total, k) for k in range(neg+1))
                if pos > neg and 2 * mass * 10 <= 2**total:
                    expected += prod(probs[k] for k in states)
            self.assertAlmostEqual(expected, p.favorable(9, .2, .05, missing, divisor=10))

    def test_exact_reference_and_limits(self):
        for n in (32, 96, 288):
            both = p.favorable(n, .175, .05) + p.favorable(n, .05, .175)
            self.assertAlmostEqual(both, sensitivity(n, .175, .05, 1/p.DIVISOR))
        self.assertEqual(p.critical(9), -1)
        self.assertEqual(p.critical(10), 0)
        self.assertEqual(p.favorable(96, 0, 0), 0.)
        self.assertEqual(p.favorable(96, 1., 0), 1.)
        self.assertEqual(p.favorable(96, .2, .05, 96), 0.)
        self.assertRaises(ValueError, p.favorable, 8, -.1, .2)
        self.assertRaises(ValueError, p.favorable, 8, .1, .2, 9)

    def test_budget_and_holdout(self):
        self.assertEqual(p.proposed_n(395), 288)
        self.assertRaises(ValueError, p.proposed_n, 383)
        self.assertLess(p.favorable(280, .15, .05), .80)
        self.assertGreater(p.favorable(288, .15, .05), .80)
        self.assertGreater(p.favorable(288, .175, .05, 3), .80)
        self.assertLess(p.favorable(288, .15, .05, 3), .80)
        costs = p.budget(288)
        self.assertEqual(costs["logical_total"], 41472)
        self.assertEqual(costs["proposed_cap_total"], 46080)
        self.assertEqual(costs["distinct_tasks"], 864)
        self.assertEqual(costs["evaluation_total"], 27648)


class Holdout(unittest.TestCase):
    def test_final_development_set_excluded(self):
        for domain in pilot.FIELDS:
            blocked = h.exclusions(domain)
            self.assertEqual(len(blocked)-len(h.before_continuity(domain)), 320)
            for group in h.last.build("g35-" + domain)["groups"]:
                self.assertFalse(h.accept(domain, group["family"], blocked))

    def test_renaming_reordering_and_codebook(self):
        for domain in pilot.FIELDS:
            group = pilot.make_family(domain, "fixture", 1)
            field = pilot.FIELDS[domain]
            job = group["tests"]["early"][0]
            copy = deepcopy(job)
            if domain == "route":
                names = {"S": "S", "T": "T"}
                for layer in copy["layers"]:
                    names.update({k: k.lower() for k in layer})
                    layer[:] = [names[k] for k in reversed(layer)]
            else:
                names = {k: k.lower() for k in copy["jobs"]}
                copy["jobs"] = [names[k] for k in reversed(copy["jobs"])]
                copy["before"] = [[names[x], names[y]] for x, y in reversed(copy["before"])]
            copy["tariff"] = {f"t{v}": v for v in range(1, 10)}
            copy[field] = [[names.get(x, x), names[y], f"t{fee}"]
                           for x, y, fee in reversed(copy[field])]
            self.assertEqual(h.key(domain, job), h.key(domain, copy))
            copy[field][0][2] = "t1" if copy[field][0][2] != "t1" else "t2"
            self.assertNotEqual(h.key(domain, job), h.key(domain, copy))
            self.assertEqual(h.key(domain, job, priced=False), h.key(domain, copy, priced=False))

    def test_any_overlap_rejects_whole_history_without_polluting_pool(self):
        for domain in pilot.FIELDS:
            group = pilot.make_family(domain, "fixture", 2)
            for job in h.tasks(group):
                seen = {h.key(domain, job)}
                self.assertFalse(h.accept(domain, group, seen))
                self.assertEqual(len(seen), 1)
            fresh = set()
            self.assertTrue(h.accept(domain, group, fresh))
            self.assertEqual(len(fresh), 6)
            self.assertFalse(h.accept(domain, group, fresh))

    def test_public_pilot_exclusion_and_private_binding(self):
        self.assertEqual(fingerprint([1, 3, 2]), fingerprint([2, 3, 1]))
        exclusions = h.public_rollup_exclusions()
        self.assertEqual(len(exclusions), 126)
        for label in ("release-v48-crossed-notes", "release-v60-search-fee"):
            path = Path(h.__file__).with_name("benchmark-results") / label / "plan.json"
            for row in json.loads(path.read_bytes())["schedule"]:
                self.assertIn(fingerprint(row["amounts"]), exclusions)
                for old in row["old"]:
                    self.assertIn(fingerprint(old), exclusions)
        self.assertRaises(ValueError, h.rollup_exclusions, {"excluded": []}, {})
