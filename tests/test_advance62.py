"""Prospective tests of the assigned-start replication and its negative controls."""

from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import advance62_design as d, advance62_request as api
from rigidity_benchmark import advance62_trial as trial, advance62_score as score
from rigidity_benchmark import timing61_trial as prior
from rigidity_benchmark.inspection_timing import CHECK, FINISH, WAIVE
from rigidity_benchmark.rollup43_check import fixture


class AdvanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("91"*32)
        cls.group = cls.plan["schedule"][0]
        cls.jobs = {r["cell"]: r for r in cls.group["sequence"]}
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"example", cls.plan, trial.scripted, [0]*40)

    def test_fixed_budget(self):
        self.assertEqual(d.qualification(self.plan)["possible_calls"], 216)
        self.assertEqual(len(d.allowed_slots(self.plan)), 8*(2*3+1+5*2*2))
        self.assertEqual(len(d.lottery()), 40)
        self.assertEqual((d.ATTEMPT_CAP, d.BODY_BOUND), (232, 32768))
        self.assertEqual(d.SOURCE, "gemini-3.5-flash-lite")

    def test_cannot_substitute_a_menu(self):
        altered = deepcopy(self.plan)
        altered["schedule"][0]["sequence"][0]["paid"] = 3
        with self.assertRaises(ValueError):
            d.allowed_slots(altered)
        for bad in ([0]*39, [False]*40, [0]*39+[2]):
            with self.assertRaises(ValueError):
                d.assign(self.plan, bad)

    def test_pair_order(self):
        a = d.assign(self.plan, [0]*40)
        b = d.assign(self.plan, [1]*40)
        for group in self.plan["schedule"]:
            jobs = group["sequence"]
            for x, y in zip(jobs[::2], jobs[1::2], strict=True):
                self.assertEqual(x["cell"], y["cell"])
                self.assertEqual(x["scene"], y["scene"])
                self.assertEqual((a[x["slot"]], b[x["slot"]]), d.ARMS)
                self.assertEqual(a[y["slot"]], b[x["slot"]])

    def test_unchanged_original_wire(self):
        for g in self.plan["schedule"]:
            for r in g["sequence"]:
                if r["cell"] != "A4":
                    continue
                for prefix in api.prefixes(r):
                    for note in (None, "Consider both tickets."):
                        x = api.request(g, r, prefix, [], note)
                        y = prior.request(g, r, prefix, [], note)
                        self.assertEqual(x.wire_bytes(), y.wire_bytes())

    def test_twin_wires(self):
        for g in self.plan["schedule"]:
            api.matched_jobs(g)
            jobs = {r["cell"]: r for r in g["sequence"]}
            for loss in ("4", "10"):
                left, right = jobs["B"+loss], jobs["C"+loss]
                for a, b in zip(api.prefixes(left), api.prefixes(right), strict=True):
                    x = api.request(g, left, a, [], None).wire_bytes()
                    y = api.request(g, right, b, [], None).wire_bytes()
                    self.assertNotEqual(x, y)
                    data = json.loads(x)["contents"][0]["parts"][0]["text"]
                    packet = json.loads(data)
                    self.assertEqual(set(packet), {"operation", "rules", "job", "history"})
                    self.assertEqual(set(packet["job"]), {"rates", "preassigned_stage", "inspection_fee",
                                                          "deposit", "returned_if_changed", "recorded", "actions"})
                    self.assertEqual(list(packet["job"]["rates"]["gold"]), sorted(g["names"]))
                    for card in packet["job"]["rates"].values():
                        for i in (0, 7):
                            self.assertEqual(card[g["names"][i]], 34)
                    self.assertEqual(packet["job"]["recorded"][0]["by_sheet"],
                                     dict(blue=g["names"][0], gold=g["names"][0]))

    def test_accounting_all_360_continuations(self):
        seen = 0
        for k, r in self.jobs.items():
            for mode in (CHECK, WAIVE):
                for left, right in product(range(8), repeat=2):
                    if mode == WAIVE and left != right:
                        continue
                    path = api.opening(r) + ((mode,)*2, (FINISH[left], FINISH[right]))
                    row = score.trace(r, path)
                    rates = api.material(self.group, r, api.opening(r))["rates"]
                    for pos, (tag, choice) in enumerate(zip(api.base.tags(self.group), (left, right))):
                        paid = 14 + 2*(mode == CHECK) + rates[tag][self.group["names"][choice]]
                        paid -= 14 if choice == r["paid"] else 14-r["lost"]
                        self.assertEqual(row["paid"][pos], paid)
                    floor = 64 if r["lost"] == 4 else 68
                    self.assertEqual(sum(row["paid"]), floor+row["decision_loss"]+row["routing_loss"])
                    seen += 1
        self.assertEqual(seen, 360)

    def test_illegal_linked_delivery(self):
        r = self.jobs["C4"]
        with self.assertRaises(ValueError):
            score.trace(r, api.opening(r)+((WAIVE, WAIVE), (FINISH[0], FINISH[7])))
        with self.assertRaises(ValueError):
            score.trace(r, api.opening(self.jobs["B4"]))

    def test_dropout_not_tie(self):
        missing = deepcopy(self.report)
        for row in missing["rows"]:
            if row["owner"] == 1 and row["arm"] == "procedure":
                initial = api.opening(row)
                if row["cell"] == "A4":
                    row["outcome"] = score.trace(row, initial+((WAIVE, WAIVE),))
                if row["cell"] == "B4":
                    row["outcome"] = score.trace(row, initial)
        table = score.summarize(self.plan, missing)
        self.assertEqual(table["cells"]["A4"]["pairs"]["forward"], 8)
        self.assertEqual(table["cells"]["A4"]["pairs"]["joint"], 7)
        self.assertEqual(table["cells"]["A4"]["procedure"]["incomplete_cost"], 28)
        self.assertEqual(table["twins"]["4"]["directions"]["missing"]["same"], 1)
        self.assertFalse(any(table["screens"].values()))

    def test_high_waiver(self):
        r = self.jobs["C10"]
        held = api.opening(r)
        skip = score.trace(r, held+((WAIVE, WAIVE), (FINISH[7],)*2))
        look = score.trace(r, held+((CHECK, CHECK), (FINISH[7], FINISH[1])))
        self.assertEqual((sum(skip["paid"]), sum(look["paid"])), (68, 70))
        self.assertEqual((skip["decision_loss"], look["decision_loss"]), (0, 2))

    def test_sign_and_specificity(self):
        data = score.summarize(self.plan, self.report)
        self.assertTrue(all(data["screens"].values()))
        self.assertEqual(data["twins"]["4"]["signed_B_minus_C"]["net"], 8)
        flipped = deepcopy(self.report)
        flipped["allocation"] = [1]*40
        for row in flipped["rows"]:
            row["arm"] = d.ARMS[1-row["position"]]
        opposite = score.summarize(self.plan, flipped)
        self.assertFalse(any(opposite["screens"].values()))
        self.assertEqual(opposite["cells"]["A4"]["pairs"]["reverse"], 8)
        self.assertEqual(opposite["twins"]["4"]["signed_B_minus_C"]["net"], -8)

    def test_uniform_suppression_is_insufficient(self):
        def general(req):
            if "waive" in req.actions() and "saved_experience" in req.content:
                return fixture(req, "waive", {})
            return trial.scripted(req)
        with TemporaryDirectory() as tmp:
            report, _ = trial.execute(Path(tmp)/"constant", self.plan, general, [1]*40)
        result = score.summarize(self.plan, report)
        self.assertEqual(result["screens"], dict(replication=True, practiced_specific=False))
        self.assertEqual(result["twins"]["4"]["directions"]["forward"]["forward"], 8)

    def test_exact_rule(self):
        data = score.summarize(self.plan, self.report)
        pairs = data["cells"]["A4"]["pairs"]
        for net, gap, expected in ((2, 4, False), (3, 0, False), (3, 1, True)):
            pairs.update(net=net, joint_gap=gap)
            self.assertEqual(score.screens(data["cells"], data["twins"])["replication"], expected)

    def test_rebuild_and_splice_detection(self):
        self.assertEqual(trial.qualify(self.plan)["checkpoints"], 90)
        for field in ("owner", "cell", "arm", "paid"):
            report = deepcopy(self.report)
            report["rows"][0][field] = "bad"
            with self.assertRaises(ValueError):
                score.summarize(self.plan, report)
        with self.assertRaises(ValueError):
            score.summarize(self.plan, dict(self.report, rows=self.report["rows"][:-1]))
