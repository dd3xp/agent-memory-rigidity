"""Check the two count contrasts against hand-built support patterns."""

from copy import deepcopy
from pathlib import Path
import runpy
import unittest


ROOT = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/"identification-controls"/"opening-counts"
tools = runpy.run_path(str(ROOT/"recount.py"))


def grid(positions):
    cells = []
    for m in (8, 16):
        for k in (3, 5):
            p, f = positions.get((m, k), (0, 0))
            cells.append(dict(methods=m, cheaper=k, entries=20, changed=True, n=3,
                              procedure=dict(old=p), facts=dict(old=f)))
    return dict(cells=cells, admissions=3)


def compare(data):
    return tools["relay"](data, 20, (8, 16), (3, 5))


class OpeningCounts(unittest.TestCase):
    def test_one_decision_has_two_opposite_slopes(self):
        r = compare(grid({(16, 3): (1, 0)}))
        self.assertEqual((r["contribution_rank"], r["net_methods"], r["net_cheaper"]), (1, "1/6", "-1/6"))

    def test_ties_contribute_nothing(self):
        r = compare(grid({(8, 3): (2, 2)}))
        self.assertEqual((r["total_returns"], r["contribution_rank"]), (4, 0))

    def test_two_cells_are_not_necessarily_independent_directions(self):
        for c, rank in (((8, 5), 1), ((16, 5), 2)):
            r = compare(grid({(16, 3): (1, 0), c: (0, 1)}))
            self.assertEqual((r["contributing_cells"], r["contribution_rank"]), (2, rank))

    def test_controls_do_not_enter_the_main_grid(self):
        source = grid({})
        data = deepcopy(source)
        data["cells"] += [dict(changed=False, entries=20), dict(changed=True, entries=28)]
        self.assertEqual(compare(data), compare(source))
        data["cells"].append(data["cells"][0])
        with self.assertRaises(ValueError):
            compare(data)

    def test_equal_price_counts_do_not_enter_k_contrast(self):
        entries = [dict(width=w, split=s, changed=True, n=3, procedure=dict(old=int(w == 10 or not s)),
                        facts=dict(old=1)) for w in (10, 60, 110, 160) for s in (False, True)]
        r = tools["pricing"](dict(cells=entries, admissions=3))
        self.assertEqual((r["per_panel"], r["old_change"], r["change_of_gap"]), (9, [-3, 0], "-1/3"))
