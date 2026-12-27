"""Synthetic exercises only. No recorded histories or external traffic."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import breadth54_design as d
from rigidity_benchmark import breadth54_trial as trial
from rigidity_benchmark import breadth54_score as score
from rigidity_benchmark.pick52_trial import fixture, scripted


def replace_workflows(report, keep):
    for a, b in zip(report["rows"][::2], report["rows"][1::2], strict=True):
        p, f = (a, b) if a["arm"] == "procedure" else (b, a)
        if not keep(p):
            p["outcome"] = deepcopy(f["outcome"])


class BreadthTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("67"*32)
        cls.coins = [0, 1]*30
        with TemporaryDirectory() as tmp:
            cls.report, cls.audit = trial.execute(Path(tmp)/"suite", cls.plan, scripted, cls.coins)

    def test_order_balance_and_input_lock(self):
        requests, pin = trial.freeze(self.plan, self.report["histories"], self.coins)
        flipped, other = trial.freeze(self.plan, self.report["histories"], [1-x for x in self.coins])
        self.assertEqual(len(requests), 120)
        self.assertEqual(pin["history_sha256"], other["history_sha256"])
        for s, r in requests.items():
            self.assertNotEqual(r.wire_bytes(), flipped[s].wire_bytes())
            for field in ("job", "history", "rules"):
                self.assertEqual(r.content[field], flipped[s].content[field])
            self.assertNotIn("split", r.content)
            self.assertNotIn("many", r.content)

    def test_expensive_copying_alone_is_not_a_trend(self):
        self.assertEqual(trial.qualify(self.plan)["scripted_slots"], 129)
        out = score.summarize(self.plan, self.report)
        self.assertFalse(out["directional"])
        self.assertFalse(out["stop_same_endpoint"])
        flat = out["trends"][0]["flat"]
        self.assertEqual(flat["totals"], [3]*4)
        self.assertEqual((flat["numerator"], flat["denominator"], flat["tied"]), (0, 30, 3))
        for group in out["open_totals"]:
            self.assertEqual(group["paid_gap"], 48 if group["changed"] else 0)

    def test_increase_with_opposite_interaction(self):
        r = deepcopy(self.report)
        replace_workflows(r, lambda p: p["width"] > 60 and not p["split"])
        out = score.summarize(self.plan, r)
        self.assertTrue(out["directional"])
        old = out["trends"][0]
        self.assertEqual(old["flat"]["totals"], [0, 0, 3, 3])
        self.assertEqual(old["flat"]["positive"], 3)
        self.assertEqual(old["split_minus_flat"]["relative_to_ten"], [0, 0, -3, -3])
        self.assertEqual(old["split_minus_flat"]["numerator"], -12)
        self.assertEqual(old["split_minus_flat"]["negative"], 3)
        self.assertEqual(out["trends"][2]["flat"], old["flat"])

    def test_stop_and_reversal(self):
        for keep, expected in [(lambda p: False, 0), (lambda p: p["owner"] == 1, 1),
                               (lambda p: p["width"] < 60, 3), (lambda p: p["split"] and p["width"] > 60, 3),
                               (lambda p: p["width"] in (60, 160), 3)]:
            r = deepcopy(self.report)
            replace_workflows(r, keep)
            out = score.summarize(self.plan, r)
            self.assertEqual(out["discordant_histories"], expected)
            self.assertEqual(out["stop_same_endpoint"], expected < 2)
            self.assertFalse(out["directional"])

    def test_local_swap_and_dearer_alternative(self):
        from itertools import product
        r = deepcopy(self.report)
        for x in r["rows"]:
            if x["arm"] == "facts" and x["changed"] and x["width"] == 60:
                spec = d.job(self.plan["schedule"][x["owner"]-1], x)
                opts = spec["options"]
                rows = next(y for y in product(*opts.values()) if sum(t[2] for t in y) == 21
                            and abs(sum(t[1] for t in y)) <= spec["max_abs_error"])
                x["outcome"] = dict(status="submitted", error=sum(t[1] for t in rows), accepted=True,
                                    choices={k: t[0] for k, t in zip(opts, rows, strict=True)}, cost=21)
        out = score.summarize(self.plan, r)
        self.assertEqual(out["trends"][3]["flat"]["totals"], [0, 3, 0, 0])
        self.assertEqual(out["trends"][1]["flat"]["totals"], [3, 0, 3, 3])
        for cell in out["cells"]:
            if cell["width"] == 60 and cell["changed"]:
                self.assertEqual(cell["procedure"]["lower"], 3)
                self.assertEqual(cell["facts"]["local_other"], 3)
                self.assertEqual(cell["paid_gap"], -9)

    def test_signed_reverse_pair(self):
        r = deepcopy(self.report)
        for a, b in zip(r["rows"][::2], r["rows"][1::2], strict=True):
            a["outcome"], b["outcome"] = b["outcome"], a["outcome"]
        out = score.summarize(self.plan, r)
        self.assertEqual(out["trends"][2]["split"]["totals"], [-3]*4)
        self.assertEqual(out["trends"][1]["flat"]["totals"], [-3]*4)

    def test_misses_count_but_have_no_joint_cost(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["arm"] == "facts" and r["changed"] and r["width"] == 10:
                r["outcome"] = dict(status="invalid", choices=None, accepted=False, cost=0, error=None)
        out = score.summarize(self.plan, report)
        self.assertEqual(out["trends"][4]["split"]["totals"], [3, 0, 0, 0])
        self.assertEqual(out["trends"][2]["flat"]["totals"], [0, 3, 3, 3])
        self.assertEqual(out["trends"][0]["flat"]["denominator"], 30)
        self.assertEqual(sum(r["paid_gap"] is None for r in out["cells"]), 2)

    def test_no_partial_estimate(self):
        report = deepcopy(self.report)
        report["rows"].pop()
        with self.assertRaises(ValueError):
            score.summarize(self.plan, report)

    def test_reject_mutations(self):
        for field in ("split", "changed"):
            report = deepcopy(self.report)
            x = report["rows"][0]
            x[field] = not x[field]
            with self.assertRaises(ValueError):
                score.summarize(self.plan, report)
        report = deepcopy(self.report)
        report["rows"][0]["outcome"]["cost"] += 1
        with self.assertRaises(ValueError):
            score.summarize(self.plan, report)

    def test_no_admission(self):
        def absent(req):
            return fixture(req, "save_workflow", {"workflow": ""}) if req.memory else scripted(req)
        with TemporaryDirectory() as tmp:
            report, calls = trial.execute(Path(tmp)/"suite", self.plan, absent, self.coins)
        self.assertEqual(len(calls), 9)
        self.assertFalse(score.summarize(self.plan, report)["estimate"])

    def test_checkpoint_guard(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/"suite"
            trial.execute(dest, self.plan, scripted, self.coins)
            with self.assertRaises(FileExistsError):
                trial.execute(dest, self.plan, scripted, self.coins)
            (dest/"locked.json").write_text("{}", encoding="utf8")
            with self.assertRaises(ValueError):
                trial.execute(dest, self.plan, scripted, self.coins, replay=True)
