"""Protocol checks on artificial bills, notes and counterexamples only."""

from collections import Counter
from copy import deepcopy
from itertools import product
import json
import unittest

from rigidity_benchmark import reversal63_design as d
from rigidity_benchmark import reversal63_request as api
from rigidity_benchmark import reversal63_score as score
from rigidity_benchmark import reversal63_trial as trial
from rigidity_benchmark.rollup43_check import fixture

ADAPT = (1, 1, 0, 0)
REPEAT = (1, 0, 1, 0)


def fabricated(blocks, cheaper=8):
    rows = {}
    for k, strategies in enumerate(blocks):
        for arm, sequence in zip(d.ARMS, strategies, strict=True):
            for (price, label), bit in zip(product(d.TEST, d.LABELS), sequence, strict=True):
                service = "review" if bit else "bundle"
                result = score.trace({}, dict(price=price, rate=22), service, [0, bit])
                rows[k, label, price, arm] = result
    return score.panel(rows, {label: dict(both_cheaper=cheaper) for label in d.LABELS})


class ReversalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("13"*32)
        cls.report = trial.example(cls.plan)[0]

    def test_balanced_displays_and_calls(self):
        a = d.qualification(self.plan)
        self.assertEqual((a["blocks"], a["histories"], a["heldout_pairs"]), (8, 16, 32))
        self.assertEqual(Counter(v["phase"] for v in d.allowed_slots(self.plan).values()),
                         dict(acquisition=80, evaluation=128))
        self.assertEqual(trial.qualify(self.plan)["checkpoints"], 82)

    def test_lottery_invalid(self):
        for bad in ([], [[0, 1]]*8, [[0, False, 0, 1]]*8, [[0, 1, 0, 2]]*8):
            with self.assertRaises(ValueError):
                d.assign(self.plan, bad)

    def test_schedule_tamper(self):
        plan = deepcopy(self.plan)
        plan["schedule"][0]["practice"][0]["rate"] = 22
        with self.assertRaises(ValueError):
            d.assign(plan, d.lottery())

    def test_legal_graph_and_wire(self):
        seen = 0
        groups = d.assign(self.plan, [[0]*4]*8)
        for g in groups:
            for r in g["practice"] + g["sequence"][::2]:
                job = api.material(g, r, None)
                services = job["services_per_ticket"]
                req = api.decide("dummy", job, [])
                self.assertEqual(req.actions(), [v["service"] for v in services])
                self.assertEqual([t["name"] for t in json.loads(req.wire_bytes())["tools"][0]["functionDeclarations"]],
                                 req.actions())
                for v in services:
                    service = v["service"]
                    for a, b in product(g["names"], repeat=2):
                        if service == "bundle" and a != b:
                            continue
                        args = dict(zip(api.tags(g), [a, b], strict=True))
                        data = dict(action="deliver_separate", **args) if service == "review" else dict(action="deliver", plan=a)
                        total = sum(job["rates"][k][x]+v["price"]+4*(x != job["prepaid_plan"]) for k, x in args.items())
                        final = score.trace(g, r, service, api.routes(g, service, data))
                        self.assertEqual(final["bill"], total)
                        seen += 1
        self.assertEqual(seen, 16*4*72)

    def test_missing_service_and_prefix(self):
        def stop(req):
            if req.slot in ("formal-0001", "formal-0004"):
                return fixture(req, "unknown", {})
            if req.slot == "formal-0005":
                self.assertFalse(any(o["delivered"] for o in req.content["history"]))
                return fixture(req, "save_workflow", dict(workflow="Try again"))
            return trial.scripted(req)

        report, _, _ = trial.example(self.plan, stop)
        h = report["histories"][0]
        self.assertEqual([o["paid"] for o in h["practice"]], [28, 30])
        self.assertTrue(report["enrollment"][0]["admitted"])
        self.assertEqual(score.summarize(self.plan, report)["attempted"], 64)

    def test_missing_note_never_replaced(self):
        def stop(req):
            if req.slot == "formal-0005":
                return fixture(req, "save_workflow", dict(workflow="a "*161))
            return trial.scripted(req)

        report, calls, _ = trial.example(self.plan, stop)
        stats = score.summarize(self.plan, report)
        self.assertEqual((len(calls), stats["attempted"], stats["pairs"]), (200, 60, 32))
        for key in d.TEST:
            self.assertEqual(stats["contrasts"][key]["complete_blocks"], 7)
        self.assertFalse(stats["bilateral"])

    def test_bad_action_never_tie(self):
        def fault(req):
            return fixture(req, "unknown", {}) if req.slot == "formal-0006" else trial.scripted(req)

        report, calls, _ = trial.example(self.plan, fault)
        a = score.summarize(self.plan, report)
        counts = a["cells"]["low"]["review"]["paired"]
        self.assertEqual((len(calls), counts["observed"], counts["same_service"]), (207, 7, 7))
        self.assertFalse(a["bilateral"])

    def test_bad_dispatch_never_delivery(self):
        def fault(req):
            return fixture(req, "deliver_separate", {}) if req.slot == "formal-0007" else trial.scripted(req)

        stats = score.summarize(self.plan, trial.example(self.plan, fault)[0])
        bill = stats["cells"]["low"]["review"]["paired"]
        self.assertEqual((bill["observed"], bill["joint"], bill["missing_delivery_pair"]), (8, 7, 1))
        self.assertFalse(stats["bilateral"])

    def test_changed_bill_or_assignment(self):
        for key, value in (("arm", "procedure"), ("outcome", {"service": None, "routes": None})):
            report = deepcopy(self.report)
            report["rows"][0][key] = value
            with self.assertRaises(ValueError):
                score.summarize(self.plan, report)

    def test_separate_final_loss(self):
        r = dict(price="low", rate=22)
        f = score.trace({}, r, "review", [0, 0])
        p = score.trace({}, r, "bundle", [0, 0])
        v = score.comparison([(f, p)], dict(bundle=72, review=68))
        self.assertEqual((v["cost_change"], v["service_change"], v["dispatch_change"]), (-4, 4, -8))
        with self.assertRaises(ValueError):
            score.trace({}, r, "bundle", [0, 1])

    def test_screen_needs_strong_practice(self):
        self.assertTrue(fabricated([(ADAPT, REPEAT)]*8, 6)["bilateral"])
        self.assertFalse(fabricated([(ADAPT, REPEAT)]*8, 5)["bilateral"])

    def test_changes_driven_by_facts(self):
        data = fabricated([((0, 1, 0, 0), (0,)*4)]*3 + [((1, 1, 0, 1), (1,)*4)]*3 + [(ADAPT, ADAPT)]*2)
        self.assertFalse(data["bilateral"])
        self.assertEqual([k for k, v in data["screens"].items() if not v], ["absolute_procedure_order"])

    def test_same_signs_different_overlap(self):
        a = fabricated([(ADAPT, REPEAT)]*3 + [(ADAPT, ADAPT)]*5)
        b = fabricated([(ADAPT, (1, 0, 0, 0))]*3 + [(ADAPT, (1, 1, 1, 0))]*3 + [(ADAPT, ADAPT)]*2)
        self.assertTrue(a["bilateral"] and b["bilateral"])
        self.assertEqual(a["contrasts"], b["contrasts"])
        self.assertEqual([v["overlap"]["both_actions_and_dearer"] for v in (a, b)], [3, 0])

    def test_all_256_response_rules(self):
        c = Counter()
        for f, p in product(product((0, 1), repeat=4), repeat=2):
            a = fabricated([(f, p)]*8)
            if a["screens"]["positive_interactions"]:
                c["positive"] += 1
                c["workflow_optimal"] += int(p == ADAPT)
                c["ignores_practice"] += int(p[0] == p[1] and p[2] == p[3])
                c["both_losses"] += int(f[1] > p[1] and f[2] < p[2])
            if a["bilateral"]:
                c["passes"] += 1
                c["perfect_facts"] += int(f == ADAPT)
        self.assertEqual(c, dict(positive=25, workflow_optimal=1, ignores_practice=4,
                                 both_losses=9, passes=4, perfect_facts=1))

    def test_body_and_send_caps(self):
        def echo(url, body, key, kind):
            return body
        send = trial.bounded_sender(echo)
        g = d.assign(self.plan, d.lottery())[0]
        body = trial.request(g, g["practice"][0], None, [], None).wire_bytes()
        with self.assertRaises(ValueError):
            send(None, body+b" "*32768, None, "google")
        for _ in range(224):
            self.assertEqual(send(None, body, None, "google"), body)
        with self.assertRaises(ValueError):
            send(None, body, None, "google")
