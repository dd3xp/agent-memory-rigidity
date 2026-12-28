"""No network. Exercise actual tool parsing, matched requests, accounting and branch freezes."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark import awm64_design as d
from rigidity_benchmark import awm64_fee as fee
from rigidity_benchmark import awm64_trial as t
from rigidity_benchmark.awm64_memory import StudyRequest, rule_library, successful, valid_library
from rigidity_benchmark.awm64_score import fee_pair, fee_score, main_score, screen, service_score
from rigidity_benchmark.durable_native import DurableNative, NativeArchive
from rigidity_benchmark.price44_design import optimize
from rigidity_benchmark.price44_request import ORDERS, remember, submit
from rigidity_benchmark.rollup43_check import fixture
from rigidity_benchmark.rollup43_request import NAMES

LIBRARY = dict(workflows=[dict(goal="Example", steps=[dict(state="table", action="publish")])])


def synthetic_call(data):
    op = data["operation"]
    if op == "save_workflow_memory":
        return "save_workflow", {"workflow": "example"}
    if op == "induce_workflows":
        return "save_workflows", deepcopy(LIBRARY)
    job = data["job"]
    saved = data.get("saved_experience")
    if op == "publish_rollup":
        if saved:
            bits = optimize(data["historical_facts"][0]["job"])[1]
        else:
            bits = optimize(job)[1]
        return "publish_rollup", dict(zip(NAMES, [ORDERS[int(b)] for b in bits], strict=True))
    if job["selected_service"] is None:
        fees = {v["service"]: v["price"] for v in job["services_per_ticket"]}
        review = fees["review"] - fees["bundle"] == 2 and not (saved and not fees["bundle"])
        return ("review" if review else "bundle"), {}
    if job["selected_service"] == "bundle":
        return "deliver", {"plan": job["prepaid_plan"]}
    return "deliver_separate", {color: min(prices, key=prices.get) for color, prices in job["rates"].items()}


def sample(req):
    return fixture(req, *synthetic_call(req.content))


def fake_sender(url, body, key, kind):
    data = json.loads(json.loads(body)["contents"][0]["parts"][0]["text"])
    name, args = synthetic_call(data)
    part = dict(functionCall=dict(name=name, args=args))
    result = dict(modelVersion=url.split("/models/")[1].split(":")[0], responseId="fixture",
                  candidates=[dict(finishReason="STOP", content=dict(parts=[part]))])
    return 200, {}, canonical(result), None


def simulate(root):
    plan = d.build("1" * 64)
    allow = d.allowed_slots(plan)
    adapters = {k: DurableNative(root, {s: v for s, v in allow.items() if v["lane"] == k},
                                 {"google": "https://fixture.invalid"}, {"google": "fixture"},
                                 sender=t.bounded_sender(fake_sender, k)) for k in d.MODELS}
    first = t.execute(root/"suite", plan, adapters)
    archive = NativeArchive(root)
    second = t.execute(root/"suite", plan, dict.fromkeys(d.MODELS, archive), replay=True)
    archive.complete()
    if canonical(first) != canonical(second):
        raise ValueError("Offline native replay mismatch")
    return plan, first


class AwmTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("1" * 64)

    def test_v47_and_feasible_choices(self):
        self.assertEqual(d.qualification(), dict(jobs=320, fee_paths=360, procs=40960))
        self.assertEqual(len(d.allowed_slots(self.plan)), 2504)
        for lane in ("main31", "main35"):
            for a, b in zip(self.plan[lane], d.replica()["schedule"]):
                self.assertEqual([d.h.task(a, item=x) for x in a["sequence"][::4]],
                                 [d.h.task(b, item=x) for x in b["sequence"][::2]])

    def test_native_request_parity(self):
        g = self.plan["main35"][0]
        for req in (submit("x", d.h.task(g, old=0)), remember("x", [])):
            self.assertEqual(req.wire_bytes(), StudyRequest("x", req.model, req.content).wire_bytes())
            other = StudyRequest("x", d.MODELS["main31"], req.content)
            self.assertEqual(req.wire_bytes(), other.wire_bytes())
            self.assertNotEqual(req.sha256, other.sha256)

    def test_no_success(self):
        g = self.plan["main31"][0]
        audit = []
        hist = t.learn(g, d.MODELS["main31"], lambda req: fixture(req, "bad", {}), audit)
        self.assertEqual(len(audit), 3)
        self.assertFalse(any(hist["notes"].values()))
        signatures = {t.heldout(g, hist, x, d.MODELS["main31"])[0].sha256 for x in g["sequence"][:4]}
        self.assertEqual(len(signatures), 1)

    def test_rules_and_workflows(self):
        episodes = [dict(accepted=True, choices=dict.fromkeys(NAMES, ORDERS[0]), job=i, cost=20)
                    for i in range(2)]
        traces = successful(episodes)
        for i in range(2):
            self.assertEqual(rule_library(traces, i)["workflows"][0]["observation"], i)
        episodes[0]["accepted"] = False
        self.assertEqual(rule_library(successful(episodes), 0)["workflows"], traces[1:])
        self.assertTrue(valid_library(LIBRARY))
        self.assertFalse(valid_library(dict(workflows=[])))
        self.assertFalse(valid_library(dict(workflows=[dict(goal="x", steps=[])])))
        self.assertFalse(valid_library(dict(workflows=[dict(goal="x", steps=[dict(action="fake")])])))

    def test_exposure_and_separation(self):
        g = self.plan["main31"][0]
        audit = []
        hist = t.learn(g, d.MODELS["main31"], sample, audit)
        self.assertEqual(len(audit), 4)
        requests = [t.heldout(g, hist, r, d.MODELS["main31"]) for r in g["sequence"][:4]]
        self.assertEqual(len({x.sha256 for x, _ in requests}), 4)
        self.assertEqual(len({bare for _, bare in requests}), 1)
        self.assertFalse(any("choices" in f for f in requests[0][0].content["historical_facts"]))

    def test_controls(self):
        # A shift in facts alone fails the absolute screen. A linear drop fails localization here.
        cells = {k: dict(net=n, note_bundle=4, bill=n*4)
                 for k, n in zip(("low0", "low1", "low2"), (4, 1, 0))}
        self.assertFalse(screen(cells, True, 8, 2))
        for i in range(3):
            cells[f"low{i}"].update(net=4-i, note_bundle=4-i)
        self.assertFalse(screen(cells, True, 8, 2))
        cells["low1"].update(net=2)
        self.assertFalse(screen(cells, True, 8, 1))
        self.assertTrue(screen(cells, True, 8, 2))
        self.assertFalse(screen(cells, False, 8, 2))

    def test_dispatch_disagreement(self):
        r = dict(rate=22, fees=[2, 0])
        f = service_score("low0", fee.trace(r, "review", [7, 7]))
        m = service_score("low0", fee.trace(r, "bundle", [0, 0]))
        difference = fee_pair([(f, m)])
        self.assertEqual(difference["service_loss"], 4)
        self.assertLess(difference["bill"], 0)

    def test_two_stages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            fee_data = t.lane_run(root, "fee", self.plan["fee"], sample)
            score = fee_score(self.plan["fee"], fee_data)
            self.assertTrue(score["descriptive_screen"])
            self.assertEqual(score["localized"], 8)
            self.assertEqual(score["cells"]["high0"]["net"], 0)
            self.assertEqual(len(fee_data["audit"]), 200)
            main = t.lane_run(root, "main31", self.plan["main31"], sample)
            score = main_score(self.plan["main31"], main)
            self.assertEqual(len(main["audit"]), 1152)
            for arm in d.ARMS[1:]:
                cell = score["assigned"]["changed_multi"]["versus_facts"][arm]
                self.assertEqual((cell["optimal_to_old"], cell["excess"]), (96, 1152))
