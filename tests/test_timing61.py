"""Instrument checks independent of real histories and private dispatch code."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from rigidity_benchmark import timing61_design as d, timing61_request as api
from rigidity_benchmark import timing61_trial as trial, timing61_score as score
from rigidity_benchmark.inspection_timing import CHECK, STAGE, FINISH, WAIVE
from rigidity_benchmark.rollup43_check import fixture


def shared(move):
    return move, move


OLD = shared(STAGE[0])
LOOK = shared(CHECK)
SKIP = shared(WAIVE)
BOTH = shared(FINISH[0])
SPLIT = FINISH[0], FINISH[1]


class TimingTrialTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("b3"*32)
        cls.g = cls.plan["schedule"][0]
        cls.jobs = {(r["start"], r["lost"]): r for r in cls.g["sequence"]}

    def test_design(self):
        q = d.qualification(self.plan)
        self.assertEqual((q["histories"], q["heldout_pairs"], q["possible_calls"]), (8, 32, 216))
        damaged = deepcopy(self.plan)
        damaged["schedule"][0]["names"].reverse()
        with self.assertRaises(ValueError):
            d.allowed_slots(damaged)
        with self.assertRaises(ValueError):
            d.assign(self.plan, [False]*32)

    def test_all_histories_and_possible_observations(self):
        for g in self.plan["schedule"]:
            for row in g["sequence"][::2]:
                prefixes = set(api.prefixes(row))
                self.assertEqual(len(prefixes), 3 if d.initial(row) else 90)
                for prefix in prefixes:
                    req = trial.request(g, row, prefix, [], None)
                    j = req.content["job"]
                    self.assertEqual(set(j), {"rates", "preassigned_stage", "inspection_fee",
                                              "deposit", "returned_if_changed", "recorded", "actions"})
                    self.assertEqual(j["preassigned_stage"], bool(d.initial(row)))
                    self.assertEqual(j["returned_if_changed"], 14-row["lost"])
                    for tag, card in zip(api.tags(g), d.PRICES, strict=True):
                        self.assertEqual([j["rates"][tag][k] for k in g["names"]], list(card))
                    self.assertEqual(len(j["recorded"]), len(prefix))
                    for event, (a, b) in zip(j["recorded"], prefix, strict=True):
                        if a in STAGE:
                            self.assertEqual([g["names"].index(event["by_sheet"][k]) for k in api.tags(g)],
                                             [STAGE.index(a), STAGE.index(b)])
                        else:
                            self.assertEqual(event, dict(action=a))

    def test_calculated_prices_do_not_leak_into_training(self):
        for r in self.g["practice"]:
            out = score.trace(r, [LOOK, OLD, SPLIT])
            self.assertEqual(out["paid"], [36, r["training_rate"]+2+r["lost"]])
            self.assertIsNone(out["gaps"])
            self.assertEqual(score.trace(r, [OLD, SKIP, BOTH])["paid"], [34, 34])

    def test_waive_is_right_only_at_high_loss_after_paying(self):
        for lost in (4, 10):
            free, fixed = [self.jobs[k, lost] for k in ("free", "assigned")]
            for seq, cost, tail in (([OLD, SKIP, BOTH], 68, [4, 0]),
                                    ([OLD, LOOK, SPLIT], 60+lost, [0, 2])):
                k = int(lost == 10)
                a, b = [score.trace(job, seq) for job in (free, fixed)]
                self.assertEqual(sum(a["paid"]), cost)
                self.assertEqual(b["paid"], a["paid"])
                self.assertEqual(a["gaps"], [min(8, lost), tail[k], 0])
                self.assertEqual(b["gaps"], [0, tail[k], 0])
            self.assertEqual(score.trace(free, [LOOK, (STAGE[0], STAGE[1]), SPLIT])["gaps"], [0, 0, 0])

    def test_missing_and_rejected_actions(self):
        r = self.jobs["free", 4]
        for path in ([OLD, SKIP, SPLIT], [LOOK, LOOK], [(STAGE[0], STAGE[1])]):
            with self.assertRaises(ValueError):
                score.trace(r, path)
        with self.assertRaises(ValueError):
            score.trace(self.jobs["assigned", 4], [LOOK, OLD, BOTH])
        o = score.trace(r, [OLD, LOOK])
        m = score.measures(r, o)
        self.assertEqual((m["entered"], m["delivered"], m["incomplete_cost"]), (1, 0, 32))
        o["paid"][0] = 0
        with self.assertRaises(ValueError):
            score.measures(r, o)

    def test_identical_without_note_and_only_refund_varies(self):
        low, high = [self.jobs["free", k] for k in (4, 10)]
        for prefix in api.prefixes(low):
            req = trial.request(self.g, low, prefix, [], "draft")
            plain = trial.request(self.g, low, prefix, [], None)
            self.assertEqual(api.bare(req, plain.content["job"], [], "draft"), plain.payload_sha256)
            other = trial.request(self.g, high, prefix, [], None)
            other.content["job"]["returned_if_changed"] = 10
            self.assertEqual(plain.wire_bytes(), other.wire_bytes())
            with self.assertRaises(ValueError):
                api.bare(req, plain.content["job"], [], "swapped")

    def test_native_decisions(self):
        r = self.jobs["free", 10]
        req = trial.request(self.g, r, (), [], None)
        self.assertEqual(req.actions(), [CHECK, "stage"])
        self.assertIsNone(req.parse(dict(name="stage", args={"plan": "?"})))
        self.assertIsNone(req.parse(dict(name="stage", args={})))
        self.assertIsNone(req.parse(dict(name=WAIVE)))
        self.assertIsNone(fixture(req, CHECK, {}, [dict(text="extra")]).text)
        self.assertEqual(req.parse(dict(name=CHECK)), dict(action=CHECK))
        for g in self.plan["schedule"]:
            for prefix in ((LOOK,), (OLD, LOOK), (OLD, SKIP)):
                req = trial.request(g, r, prefix, [], None)
                data = json.loads(req.wire_bytes())
                self.assertEqual(data["toolConfig"]["functionCallingConfig"]["mode"], "ANY")
                for index in range(8):
                    tags = api.tags(g)
                    a, b = g["names"][index], g["names"][7-index]
                    args = {tags[0]: a, tags[1]: b} if LOOK in prefix else {"plan": a}
                    resp = fixture(req, req.actions()[0], args)
                    step = api.step_for(g, prefix, json.loads(resp.text))
                    table = STAGE if len(prefix) == 1 else FINISH
                    self.assertEqual(step, (table[index], table[7-index if LOOK in prefix else index]))

    def test_all_pairs_reversed_and_no_fictitious_credits(self):
        for assigned in (False, True):
            r = self.jobs["assigned" if assigned else "free", 10]
            old = score.measures(r, score.trace(r, [OLD, SKIP, BOTH]))
            good = [OLD, LOOK, SPLIT] if assigned else [LOOK, (STAGE[0], STAGE[1]), SPLIT]
            other = score.measures(r, score.trace(r, good))
            missing = score.measures(r, score.trace(r, api.opening(r)))
            f = score.contrast(dict(facts=other, procedure=old), assigned)
            b = score.contrast(dict(facts=old, procedure=other), assigned)
            self.assertEqual((f["net"], b["net"]), (1, -1))
            self.assertEqual(f["joint_gap"], -2 if assigned else 8)
            u = score.contrast(dict(facts=missing, procedure=old), assigned)
            self.assertEqual((u["missing"], u["joint_gap"], u["procedure_only"]), (1, 0, 1))

    def test_report_integrity_and_zero_enrollment(self):
        def refuse(req):
            return fixture(req, "save_workflow", dict(workflow="")) if req.memory else trial.scripted(req)
        with TemporaryDirectory() as tmp:
            report, audit = trial.execute(Path(tmp)/"missing", self.plan, refuse, [0]*32)
            self.assertEqual((len(audit), score.summarize(self.plan, report)["pairs"]), (56, 0))
            report["enrollment"][0]["admitted"] = True
            with self.assertRaises(ValueError):
                score.summarize(self.plan, report)
            with self.assertRaises(ValueError):
                trial.execute(Path(tmp)/"bad", self.plan, refuse, [0]*32, workers=2)

    def test_no_optional_spend_or_wrong_route(self):
        req = trial.request(self.g, self.jobs["free", 4], (), [], None)
        stub = trial.bounded_sender(lambda *a: True)
        def send(kind):
            return stub(None, req.wire_bytes(), None, kind)
        with self.assertRaises(ValueError):
            send("wrong")
        for _ in range(232):
            self.assertTrue(send("google"))
        with self.assertRaises(ValueError):
            send("google")

    def test_counterexample_common_inaction_is_not_a_timing_effect(self):
        def inaction(req):
            if req.memory:
                return trial.scripted(req)
            rates = req.content["job"]["rates"]["blue"]
            old = next(k for k, v in rates.items() if v == 34)
            if WAIVE in req.actions():
                return fixture(req, WAIVE, {})
            name = "stage" if "stage" in req.actions() else "deliver"
            return fixture(req, name, dict(plan=old))

        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp)/"constant", self.plan, inaction, [1]*32)
        result = score.summarize(self.plan, report)
        self.assertFalse(result["timing_screen"] or result["cost_screen"])
        self.assertEqual(result["screenings"]["free"]["choices"]["zero"], 8)
        for key in ("free-4", "free-10", "assigned-4", "assigned-10"):
            self.assertEqual(result["cells"][key]["pairs"]["joint_gap"], 0)
        self.assertEqual(result["cells"]["free-4"]["procedure"]["first_gap"], 32)
        self.assertEqual(result["cells"]["free-10"]["procedure"]["first_gap"], 64)
        self.assertEqual(result["cells"]["assigned-10"]["facts"]["optimum"], 8)
        damaged = deepcopy(report)
        damaged["rows"][0]["position"] = 1
        with self.assertRaises(ValueError):
            score.summarize(self.plan, damaged)
