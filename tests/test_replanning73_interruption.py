"""Synthetic offline checks for the v73 partial panel."""
from fractions import Fraction
from itertools import product
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import replanning73_design as d
from rigidity_benchmark import replanning73_interruption as gap
from rigidity_benchmark import replanning73_score as s


def stream(update=None):
    out = b""
    for i, kind in enumerate(("response.created", "response.in_progress")):
        state = dict(id="fixture", model=d.MODELS["l56"], store=False, status="in_progress", output=[], usage=None)
        if i == 1:
            state.update(update or {})
        item = dict(type=kind, sequence_number=i, response=state)
        out += b"event: " + kind.encode() + b"\ndata: " + canonical(item) + b"\n\n"
    return out


class PartialTest(unittest.TestCase):
    def test_only_unresolved_frames(self):
        model = d.MODELS["l56"]
        gap.incomplete(stream(), model)
        for change in (dict(id="different"), dict(model="different"), dict(usage={"input_tokens": 0}),
                       dict(output=[{}]), dict(status="completed"), dict(error={"code": "http"}), dict(store=True)):
            self.assertRaises(ValueError, gap.incomplete, stream(change), model)
        self.assertRaises(ValueError, gap.incomplete, stream() + stream(), model)

    def test_contrast_bounds_match_every_completion(self):
        signs = dict(a=1, b=-1, c=-1, d=1)
        for values in product((0, 1, None), repeat=4):
            block = {k: dict(old=x) for k, x in zip(signs, values) if x is not None}
            bounds = gap.bounds([block], signs)
            totals = [sum(x * r for x, r in zip(xs, signs.values())) for xs in product(
                *[(0, 1) if x is None else (x,) for x in values])]
            self.assertEqual((bounds["min_total"], bounds["max_total"]), (min(totals), max(totals)))
            self.assertEqual(bounds["complete"], int(None not in values))

    def test_observed_pair_denominator(self):
        plan = d.build(gap.CELL)
        seq = [(g, x) for g in plan["groups"] for x in g["sequence"]]
        self.assertEqual(seq[gap.OBSERVED][1]["slot"], gap.GAP)
        self.assertEqual(seq[gap.OBSERVED][0]["owner"], gap.OWNER)
        rows = {}
        for g, x in seq[:gap.OBSERVED]:
            old, alt = d.tasks.anchors(g)
            same = x["arm"] == "procedure"
            rows[x["slot"]] = dict(plan=old if same else alt, cost=34 if x["changed"] == same else 22,
                                   delivered=True)
        summary = gap.describe(plan, rows)
        self.assertEqual(summary["complete_histories"], 29)
        self.assertEqual((summary["decisions"], summary["planned"]), (697, 1536))
        self.assertNotIn("tests", summary)
        pair = summary["observed"]["reversed"]["none"]["pairs"]["natural"]
        self.assertEqual((pair["joint"], pair["net_cost"]), (29, 348))
        self.assertEqual(summary["bounds"]["natural"]["complete"], 29)
        self.assertEqual(sum(m["n"] for p in summary["observed"].values()
                             for z in p.values() for m in z["arms"].values()), 697)
        rows[seq[0][1]["slot"]]["cost"] = 99
        self.assertRaises(ValueError, gap.describe, plan, rows)

    def test_incomplete_panel_retains_five_holm_positions(self):
        panels = {c: dict(tests={k: dict(sign_p=1., pos=0, neg=0, total=0) for k in s.MAIN}) for c in d.CELLS}
        panels[gap.CELL] = None
        test = panels["g35-route"]["tests"]["natural"]
        test.update(sign_p=1/256, pos=9, total=9)
        result = s.finalize(panels)
        self.assertEqual(result["family"], 20)
        self.assertIsNone(result["cells"][gap.CELL])
        self.assertEqual(test["holm_p"], Fraction(20, 256))
        self.assertFalse(test["positive"])
