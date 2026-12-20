import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.review_audit import audit, sign_test
from rigidity_benchmark.review_design import make_plan, reconstruct
from rigidity_benchmark.review_public import decisions
from rigidity_benchmark.review_score import replay, summary
from rigidity_benchmark.review_trial import execute

if __package__:
    from .test_review import PARENT, controlled
else:
    from test_review import PARENT, controlled


class TestReviewAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        notes = {}
        for _, job, data in sites.values():
            k = job["block"], job["learned"]
            notes[k] = "Fixture only"
            data["note_sha256"] = digest(canonical(notes[k]))
        cls.plan = make_plan(sites)
        out, calls = execute(Path(tmp.name)/"outputs", sites, cls.plan, notes, controlled, workers=3)
        rows = replay(sites, cls.plan, out, calls)
        cls.table = [{k: str(v) for k, v in r.items()} for r in decisions(sites, cls.plan, out, rows)]
        cls.stats = summary(rows)

    def test_independent_signs(self):
        for w in range(6):
            for l in range(6):
                dist = [sum(x) for x in product([-1, 1], repeat=w+l)]
                p = sum(abs(z) >= abs(w-l) for z in dist)/len(dist)
                self.assertEqual(sign_test([0, 0]+[1]*w+[-1]*l)["p_two_sided"], p)

    def test_mistakes_and_harms_have_different_denominators(self):
        result = audit(self.plan, self.table, self.stats)
        self.assertEqual(result["decisions"], 444)
        changes = result["pairs"]["keep"]["transitions"]
        self.assertEqual(changes["wrong"], [dict(masked="submitted_uncorrected", shown="corrected", n=55)])
        self.assertEqual(changes["correct"], [dict(masked="direct", shown="direct", n=56)])
        self.assertEqual(result["pairs"]["withdraw"]["test"]["ties"], 55)

    def test_shifted_workspace_fails(self):
        data = deepcopy(self.table)
        x = next(v for v in data if v["first_workspace"])
        x["first_workspace"] = "other"
        with self.assertRaises(ValueError):
            audit(self.plan, data, self.stats)

    def test_inconsistent_test_or_cost_fails(self):
        for key in ("primary", "correct"):
            stats = deepcopy(self.stats)
            if key == "primary":
                stats[key]["permutations"] += 1
            else:
                stats[key]["keep_masked"]["work"] += 1
            with self.assertRaises(ValueError):
                audit(self.plan, self.table, stats)
