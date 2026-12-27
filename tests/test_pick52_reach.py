"""A synthetic observational equivalence. Both policies are optimal on every job."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import pick52_design as d
from rigidity_benchmark import pick52_trial as trial
from rigidity_benchmark import pick52_rescore as rescore
from rigidity_benchmark import pick52_reach as reach


def manufactured(plan, new_arm):
    """Oracle control only. Reuse the ten-solution optimum or choose a newly feasible optimum."""
    by_slot = {x["slot"]: (g, x) for g in plan["schedule"] for x in g["sequence"]}
    coins = [1, 0]*30
    arms = d.assign(plan, coins)

    def decision(req):
        if req.slot not in by_slot:
            return trial.scripted(req)
        g, x = by_slot[req.slot]
        w, c, m = x["width"], x["changed"], x["many"]
        base = (min(w, 10), c, m)
        options = rescore.kernel(g, base)
        if c and m and w > 10 and arms[req.slot] == new_arm:
            current = rescore.kernel(g, (w, c, m))
            prior = rescore.kernel(g, (d.WIDTHS[d.WIDTHS.index(w)-1], c, m))
            options = {k: current[k] for k in current.keys()-prior.keys()}
            if sum(v["optimal"] for v in options.values()) != 25:
                raise ValueError("Unexpected new minima")
        choice = min(k for k, v in options.items() if v["optimal"])
        return trial.fixture(req, "submit_order", dict(zip(d.GROUPS, choice, strict=True)))

    with TemporaryDirectory() as tmp:
        return trial.execute(Path(tmp)/"check", plan, decision, coins)[0]


class WidthTests(unittest.TestCase):
    def test_reverse_switching_preserves_all_registered_summary_fields(self):
        root = Path(__file__).resolve().parents[1]
        plan = json.loads((root/"research/benchmark-results"/d.STUDY/"plan.json").read_bytes())
        scores = []
        for new_arm in ("facts", "procedure"):
            report = manufactured(plan, new_arm)
            out = trial.summarize(plan, report)
            self.assertTrue(out["gate"])
            self.assertEqual((24, 36), (out["matched"], out["remote"]))
            scores.append(out)
            cells = reach.tally(plan, report)
            self.assertEqual(len(cells), 24)
            for v in cells:
                n = v["n"]
                self.assertEqual(n, 3)
                self.assertEqual(v["remote"], v["remote_optimal"])
                self.assertEqual(v["remote"], n*int(v["changed"]))
                new = n*int(v["changed"] and v["many"] and v["arm"] == new_arm)
                self.assertEqual((v["above_ten"], v["added_here"], v["optimal_above_ten"]), (new, new, new))
                self.assertEqual(v["first_ten_remote"]+new, v["remote"])
        self.assertEqual(*scores)

    def test_bad_and_too_narrow_submissions(self):
        plan = d.build("3"*64)
        g = plan["schedule"][0]
        k = rescore.kernel(g, (160, True, False))
        before = rescore.kernel(g, (110, True, False))
        chosen = next(iter(k.keys()-before.keys()))
        r = dict(width=60, changed=True, many=False, outcome=dict(choices=dict(zip(d.GROUPS, chosen, strict=True))))
        self.assertEqual(reach.band(g, r), 160)
        r["outcome"]["choices"] = None
        self.assertIsNone(reach.band(g, r))
