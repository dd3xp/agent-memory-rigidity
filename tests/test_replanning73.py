"""Offline allocation, exposure, transport, scoring and native format tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import replanning73_design as d
from rigidity_benchmark import replanning73_score as s
from rigidity_benchmark import replanning73_trial as t
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.structure72_request import schema


def native(req, args):
    name = schema(req.content["operation"])["name"]
    if req.kind == "google":
        content = dict(parts=[dict(functionCall=dict(name=name, args=args))])
        return canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                              responseId=req.slot, modelVersion=req.model))
    fn = dict(type="function_call", name=name, arguments=json.dumps(args))
    result = dict(status="completed", output=[fn], reasoning=dict(effort="high"), id=req.slot, model=req.model)
    return b"data: " + canonical(dict(type="response.completed", response=result)) + b"\n\n"


def fixture(cell, req):
    domain = d.CELLS[cell][1]
    if req.memory:
        args = dict(workflow="Check current terms before using a prior solution.")
    else:
        fees = d.tasks.feasible(domain, req.content["job"])
        args = t.choices(domain, min(fees, key=fees.get))
    raw = native(req, args)
    value = req.decode_response(req.kind, raw)
    if len(req.wire_bytes()) > 32768 or json.loads(value["response"]) != args:
        raise ValueError("Fixture encoding mismatch")
    return Reply(req.model, "completed", value["response"],
                 (dict(status="completed", usage=dict(input_tokens=None, output_tokens=None,
                                                               reasoning_tokens=None)),), req.slot, None)


class MechanismTest(unittest.TestCase):
    def test_fixed_scenes(self):
        seen = {}
        for c, (model, domain) in d.CELLS.items():
            plan = d.build(c)
            self.assertEqual(len(d.qualify(plan)), 64)
            self.assertEqual(len(d.slots(plan)), 1728)
            scenes = [{k:v for k,v in g.items() if k != "sequence"} for g in plan["groups"]]
            self.assertEqual(seen.setdefault(domain, scenes), scenes)
            plan["groups"][0]["first"] ^= 1
            self.assertRaises(ValueError, d.qualify, plan)

    def test_equal_content_and_card_pair(self):
        for cell, (model, domain) in d.CELLS.items():
            g = d.build(cell)["groups"][0]
            h = t.original.learn(g, model, lambda req: fixture(cell, req), [])
            cards = [t.card(domain, h["old"][0]["plan"], a) for a in ("instruction", "record")]
            self.assertEqual(cards[0].replace(", use ", ", I used ", 1), cards[1])
            for spec in g["sequence"]:
                req = t.packet(g, h, spec, model)
                value = req.content
                plans = value.pop("legal_plans", None)
                if spec["aid"] != "none":
                    actual = d.tasks.feasible(domain, value["job"])
                    expected = [dict(action=t.choices(domain, p),
                                     **({"total_charge": fee} if spec["aid"] == "priced" else {}))
                                for p, fee in actual.items()]
                    self.assertCountEqual(plans, expected)
                else:
                    self.assertIsNone(plans)
                if spec["arm"] in ("facts", "procedure"):
                    base, _ = t.original.heldout(g, h, spec, model)
                    self.assertEqual(value, base.content)
                if spec["arm"] in ("instruction", "record"):
                    self.assertEqual(value["saved_experience"], cards[int(spec["arm"] == "record")])

    def test_absent_not_fabricated(self):
        for cell in ("g35-rollup", "l56-route"):
            g = d.build(cell)["groups"][0]
            model = d.MODELS[cell.split("-")[0]]
            h = t.original.learn(g, model, lambda req: Reply(model, "blocked", None), [])
            for spec in g["sequence"]:
                self.assertNotIn("saved_experience", t.packet(g, h, spec, model).content)

    def test_switches_and_non_delivery(self):
        a = dict(old=1, ok=True, cost=34, submitted=True)
        b = dict(old=0, ok=True, cost=22, submitted=True)
        bad = dict(old=0, ok=False, cost=9, submitted=True)
        missing = dict(old=0, ok=False, cost=None, submitted=False)
        test = s.paired([b,b,a,missing,bad], [a,a,b,a,missing])
        self.assertEqual((test["joint"], test["net_cost"], test["delta_old"]), (3,12,2))
        self.assertEqual((test["more_expensive"], test["cheaper"], test["net_bounds"]), (2,1,[-1,3]))
        self.assertEqual(s.measures([missing,bad])["rejection_charges"], 9)
        self.assertIsNone(s.paired([bad], [a])["mean_cost_difference"])

    def test_interaction_and_family(self):
        base = dict(old=0, ok=True, cost=22, submitted=True)
        block = {k: base for k in d.CONDITIONS}
        block[True,"none","procedure"] = dict(old=1, ok=True, cost=34, submitted=True)
        _, contrasts = s.summarize([block]*64)
        self.assertEqual(contrasts["show_plans"]["total"], 64)
        self.assertEqual(contrasts["show_prices"]["total"], 0)
        self.assertEqual(contrasts["natural"]["sign_p"], 2**-63)
        self.assertEqual(s.direction([1,-1,0])["sign_p"], 1)
        final = s.finalize({c:dict(tests=s.summarize([block]*64)[1]) for c in d.CELLS})
        self.assertEqual(final["family"], 20)
        self.assertEqual(contrasts["wording"]["sign_p"], 1)
        self.assertTrue(final["cells"]["l56-route"]["tests"]["show_both"]["positive"])

    def test_delivery_unknown_and_retry(self):
        plan = d.build("g35-rollup")
        g = plan["groups"][0]
        req = t.Request(g["practice"][0], plan["model"], t.original.request_content(
            "rollup", d.tasks.job(g, old=0)))
        for mode in ("timeout", "partial", "refusal"):
            with TemporaryDirectory() as temp:
                now, calls = [12345.0], []
                def simulate(url, body, key, kind):
                    calls.append(body)
                    if mode == "timeout":
                        return None, {}, b"", "TimeoutError"
                    if mode == "partial":
                        return 200, {}, b"{", "ConnectionError"
                    if len(calls) == 1:
                        return 429, {"Retry-After":"6"}, b"{}", None
                    return 200, {}, native(req, t.choices("rollup", d.tasks.anchors(g)[0])), None
                def adapter():
                    return t.Transport(Path(temp), plan, {"google":"https://example.invalid"},
                                       {"google":"fixture"}, sender=simulate, clock=lambda: now[0],
                                       sleeper=lambda t: now.__setitem__(0, now[0]+t))
                if mode == "refusal":
                    self.assertEqual(adapter()(req).status, "completed")
                    self.assertEqual(adapter()(req).status, "completed")
                    self.assertEqual(len(calls), 2)
                    self.assertGreaterEqual(now[0], 12352)
                else:
                    for _ in range(2):
                        self.assertRaises(InfrastructurePause, adapter(), req)
                    self.assertEqual(len(calls), 1)
                self.assertEqual(set(calls), {req.wire_bytes()})
