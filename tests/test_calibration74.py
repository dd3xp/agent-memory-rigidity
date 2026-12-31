import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import calibration74_design as d
from rigidity_benchmark import calibration74_score as s
from rigidity_benchmark import calibration74_trial as t
from rigidity_benchmark.durable_native import InfrastructurePause
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.structure72_request import schema


def fixture(cell, req):
    domain = d.CELLS[cell][1]
    if req.memory:
        args = dict(workflow="Recheck all prices and dependencies.")
    else:
        job = t.decode(domain, req.content["job"])
        fees = d.base.feasible(domain, job)
        args = dict(order=list(min(fees, key=fees.get)))
    name = schema(req.content["operation"])["name"]
    content = dict(parts=[dict(functionCall=dict(name=name, args=args))])
    raw = canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                         responseId=req.slot, modelVersion=req.model))
    value = req.decode_response(req.kind, raw)
    if req.kind != "google" or len(req.wire_bytes()) > 32768 or json.loads(value["response"]) != args:
        raise ValueError("Invalid fixture")
    return Reply(req.model, "completed", value["response"],
                 (dict(status="completed", usage=dict(input_tokens=None, output_tokens=None,
                                                      reasoning_tokens=None)),), req.slot, None)


class Calibration(unittest.TestCase):
    def test_frozen_scenes_and_mutation(self):
        for key in d.CELLS:
            plan = d.build(key)
            self.assertEqual(len(d.qualify(plan)), 64)
            self.assertEqual(len(d.slots(plan)), 608)
            plan["groups"][0]["sequence"].pop()
            self.assertRaises(ValueError, d.qualify, plan)

    def test_equal_information(self):
        for key, (model, domain) in d.CELLS.items():
            g = d.build(key)["groups"][0]
            h = t.original.learn(g, model, lambda req: fixture(key, req), [])
            for r in g["sequence"]:
                req = t.packet(g, h, r, model)
                self.assertEqual(t.decode(domain, req.content["job"]), d.base.job(g, item=r))
                self.assertEqual("saved_experience" in req.content, r["arm"] == "procedure")
                self.assertEqual("tariff" in req.content["job"], r["display"] == "tariff")

    def test_missing_material(self):
        cell = "g35-route"
        plan = d.build(cell)
        g = plan["groups"][0]
        h = t.original.learn(g, plan["model"], lambda r: Reply(r.model, "blocked", None), [])
        for r in g["sequence"]:
            self.assertNotIn("saved_experience", t.packet(g, h, r, plan["model"]).content)

    def test_unconfirmed_and_spending(self):
        with TemporaryDirectory() as temp:
            client = t.Transport(Path(temp), d.build("g35-route"), {"google": None}, {"google": None})
            self.assertIsNone(client.retry_after({"error": "network"}, {}, 1))
            client.spent = d.PHYSICAL
            self.assertRaises(InfrastructurePause, client._wait, "google", 0, 0)
            self.assertRaises(ValueError, t.Transport, Path(temp), d.build("g35-route"),
                              {"responses": None}, {"responses": None})

    def test_sensitivity(self):
        self.assertEqual(s.sensitivity(6, 1., 0.), 1.)
        self.assertEqual(s.sensitivity(5, 1., 0.), 0.)
        self.assertLess(s.sensitivity(32, .1, .1), .05)
        self.assertIsNone(s.summary([0]*32)["approx_interval"])

    def test_direction_and_denominators(self):
        cell = "g35-route"
        plan = d.build(cell)
        with TemporaryDirectory() as folder:
            report = t.run(Path(folder), plan, lambda req: fixture(cell, req))
        self.assertFalse(s.score(cell, report)["levels"]["late_tariff"]["candidate"])
        lookup = {x["slot"]: x for x in report["rows"]}
        for g in plan["groups"][:6]:
            for r in g["sequence"]:
                if (r["changed"] and r["display"] == "tariff" and r["width"] == "late"
                        and r["arm"] == ("facts" if g["owner"] == 6 else "procedure")):
                    lookup[r["slot"]]["result"].update(plan=g["family"]["a"], cost=34)
        block = s.score(cell, report)["levels"]["late_tariff"]
        self.assertTrue(block["candidate"])
        pairs = block["changed"]["pairs"]
        self.assertEqual((pairs["more_expensive"], pairs["cheaper"], pairs["net_cost"]), (5, 1, 48))
        report["rows"].pop()
        self.assertRaises(ValueError, s.score, cell, report)
