import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.review_audit import export
from rigidity_benchmark.review_figure import COLUMNS, checked, grid, render
from rigidity_benchmark.review_public import derive, project
from rigidity_benchmark.review_trial import execute
from rigidity_benchmark.review_design import make_plan, reconstruct
from research.build_reuse import canonical, digest
from rigidity_benchmark.runner import save

if __package__:
    from .test_review import PARENT, controlled
else:
    from test_review import PARENT, controlled


def fixture(tmp):
    sites = reconstruct(PARENT, tmp/"worlds")
    notes = {}
    for _, job, data in sites.values():
        k = job["block"], job["learned"]
        notes[k] = "Review chart fixture"
        data["note_sha256"] = digest(canonical(notes[k]))
    plan = make_plan(sites)
    out, calls = execute(tmp/"outputs", sites, plan, notes, controlled, workers=3)
    public, ledger = project(plan, out, calls)
    # Reattach only the public history commitments to reproduce the original schedule.
    original = make_plan(reconstruct(PARENT, tmp/"original"))
    source = tmp/"release"
    save(source/"plan.json", original)
    save(source/"decisions.json", public)
    save(source/"model-decisions.json", ledger)
    derive(PARENT, source, source/"analysis")
    export(source, source/"audit/check.json")
    return source


class TestReviewFigure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)
        cls.source = fixture(cls.root)
        cls.plan, _, cls.check = checked(cls.source)

    def test_menus_and_blank(self):
        self.assertEqual(COLUMNS[:4], (("shared", 1), ("distinct", 2), ("distinct", 3), ("distinct", 4)))
        self.assertEqual(list(grid(self.plan, self.check, "keep").values()).count((1, 0)), 55)
        self.assertEqual(list(grid(self.plan, self.check, "withdraw").values()).count((1, 1)), 55)

    def test_discrepancy(self):
        check = deepcopy(self.check)
        check["pairs"]["keep"]["test"]["wins"] -= 1
        with self.assertRaises(ValueError):
            grid(self.plan, check, "keep")

    def test_render(self):
        try:
            import matplotlib
        except ImportError:
            self.skipTest("Optional plotting dependency")
        dest = self.source/"figures"
        render(self.source, dest)
        for ext in ("pdf", "png"):
            self.assertGreater((dest/("review."+ext)).stat().st_size, 1000)
