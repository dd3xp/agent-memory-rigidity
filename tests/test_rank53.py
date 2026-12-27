"""Synthetic exercises only. No recorded histories or external traffic."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import rank53_design as d
from rigidity_benchmark import rank53_trial as trial
from rigidity_benchmark import rank53_score as score
from rigidity_benchmark.pick52_trial import fixture, scripted


def replace_workflows(report, keep):
    for a, b in zip(report["rows"][::2], report["rows"][1::2], strict=True):
        p, f = (a, b) if a["arm"] == "procedure" else (b, a)
        if not keep(p):
            p["outcome"] = deepcopy(f["outcome"])


class RankTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("d4"*32)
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
            self.assertNotIn("interior", r.content)
            self.assertNotIn("many", r.content)

    def test_copying_can_be_costly_with_no_menu_interaction(self):
        self.assertTrue(trial.qualify(self.plan)["synthetic_only"])
        r = score.summarize(self.plan, self.report)
        self.assertEqual(r["changed"]["partition"]["old_vs_cheaper"], [12, 12])
        self.assertEqual(r["changed"]["signs"]["tied"], 3)
        self.assertFalse(r["directional"])

    def test_interaction_without_gradient(self):
        report = deepcopy(self.report)
        replace_workflows(report, lambda p: p["interior"])
        r = score.summarize(self.plan, report)
        self.assertTrue(r["directional"])
        self.assertEqual(r["changed"]["numerator"], 12)
        self.assertEqual(r["changed"]["by_width"], [3]*4)
        self.assertEqual(r["changed"]["signs"]["positive"], 3)
        self.assertEqual(r["changed"]["slope_difference"], 0)
        self.assertFalse(any(r["changed"]["increasing"]))

    def test_reversed_interaction_and_genuine_gradient(self):
        report = deepcopy(self.report)
        replace_workflows(report, lambda p: not p["interior"] and p["width"] > 60)
        r = score.summarize(self.plan, report)
        self.assertFalse(r["directional"])
        self.assertEqual(r["changed"]["numerator"], -6)
        self.assertEqual(r["changed"]["increasing"], [True, False])
        self.assertEqual(r["changed"]["slope_difference"], -12)
        self.assertEqual(r["changed"]["slope_denominator"], 30)

    def test_floor_and_one_history_only(self):
        for keep, expected in [(lambda p: False, True), (lambda p: p["owner"] == 1 and p["interior"], False)]:
            report = deepcopy(self.report)
            replace_workflows(report, keep)
            r = score.summarize(self.plan, report)
            self.assertEqual(r["changed"]["floor"], expected)
            self.assertFalse(r["directional"])

    def test_misses_count_as_opportunities_and_are_not_paid_comparisons(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["arm"] == "facts" and r["changed"] and r["interior"] and r["width"] == 10:
                r["outcome"] = dict(status="invalid", choices=None, accepted=False, cost=0, error=None)
        out = score.summarize(self.plan, report)
        self.assertEqual(out["changed"]["partition"], dict(old_vs_cheaper=[12, 9], old_vs_failure=[0, 3]))
        self.assertEqual(out["changed"]["denominator"], 12)
        self.assertEqual(out["changed"]["numerator"], 0)
        self.assertEqual(sum(r["paid_gap"] is None for r in out["cells"]), 1)

    def test_failure_charge_is_not_excess(self):
        report = deepcopy(self.report)
        for r in report["rows"]:
            if r["arm"] != "facts" or not r["changed"] or r["width"] == 1:
                continue
            g = self.plan["schedule"][r["owner"]-1]
            j = d.job(g, r)
            pick = {k: min(v, key=lambda item: item[2]) for k, v in j["options"].items()}
            r["outcome"] = dict(status="submitted", choices={k: x[0] for k, x in pick.items()},
                                accepted=False, cost=sum(a[2] for a in pick.values()),
                                error=sum(a[1] for a in pick.values()))
        out = score.summarize(self.plan, report)
        self.assertEqual(out["changed"]["partition"]["old_vs_failure"], [12, 12])
        self.assertEqual(sum(c["facts"]["failure_work"] for c in out["cells"]), 12*(5+8))
        self.assertEqual(sum(c["facts"]["excess"] for c in out["cells"]), 0)

    def test_reject_mutations(self):
        for field in ("interior", "changed"):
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
