from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from rigidity_benchmark.repair_analysis import analyze
from rigidity_benchmark.repair_design import STUDY, WORLDS
from rigidity_benchmark.repair_figure import checked_data, glyph
from rigidity_benchmark.runner import save


class RecoveryFigureTest(TestCase):
    def test_all_four_cells_and_missing_are_distinct(self):
        cells = [{"gate": "eligible", "facts": {"repeat": a}, "procedure": {"repeat": b}}
                 for a in (0, 1) for b in (0, 1)]
        self.assertEqual([glyph(r)[0] for r in cells], ["0", "N", "F", "2"])
        self.assertEqual(glyph({"gate": "published"})[0], "·")

    def test_no_opportunity_and_duplicate_menu(self):
        report = {"study": STUDY, "mode": "scripted", "histories": [], "decision_calls": 0,
                  "physical_model_requests": 0, "usage": {}, "episodes": [
                      {"cohort": h, "world": w, "level": n, "first_slot": 0,
                       "note_first": False, "memory_available": True, "continuations": {},
                       "gate": {"gate": "published"},
                       "prefix": {"exact": True, "charged_work": 6912, "workspace": "w1"}}
                      for h in range(1, 17) for w in WORLDS for n in range(1, 5)]}
        summary, rows = analyze(report)
        with TemporaryDirectory() as d:
            root = Path(d)
            save(root/"summary.json", summary)
            save(root/"assignments.json", rows)
            changed, s = checked_data(root)
            self.assertIsNone(s["primary"]["history_mean"])
            self.assertEqual(len(changed), 64)
            root = root / "duplicated"
            root.mkdir()
            save(root/"summary.json", summary)
            save(root/"assignments.json", rows + rows[:1])
            with self.assertRaises(ValueError):
                checked_data(root)
