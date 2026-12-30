"""No network. Exercise the exact allocations, tool formats and local receipt boundary."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark import awm64_memory as prev, structure72_design as d, structure72_trial as t
from rigidity_benchmark.durable_native import InfrastructurePause, NativeArchive
from rigidity_benchmark.price44_request import ORDERS
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.structure72_request import Request, TOOLS, execute, request_content, schema


def answer(domain, plan):
    if domain == "rollup":
        return dict(zip("ABCDEFG", (ORDERS[int(b)] for b in plan), strict=True))
    return dict(order=list(plan))


def native(req, args):
    name = schema(req.content["operation"])["name"]
    if req.kind == "google":
        content = dict(parts=[dict(functionCall=dict(name=name, args=args))])
        return canonical(dict(candidates=[dict(content=content, finishReason="STOP")],
                              responseId=req.slot, modelVersion=req.model))
    fn = dict(type="function_call", name=name, arguments=json.dumps(args))
    result = dict(status="completed", output=[fn], reasoning=dict(effort="high"), id=req.slot, model=req.model)
    return b"data: " + canonical(dict(type="response.completed", response=result)) + b"\n\n"


class StructureTest(unittest.TestCase):
    def test_allocation_and_facts(self):
        self.assertEqual(len(d.CELLS), 10)
        frozen = {}
        for cell, (_, domain) in d.CELLS.items():
            plan = d.build(cell)
            d.qualify(plan)
            tasks = [[d.job(g, old=i) for i in range(2)] + [d.job(g, item=r) for r in g["sequence"][::4]]
                     for g in plan["groups"]]
            self.assertEqual(frozen.setdefault(domain, tasks), tasks)
            self.assertEqual(len(d.slots(plan)), 1152)

    def test_execution(self):
        for domain in ["route", "schedule"]:
            for g in d.build("l56-" + domain)["groups"]:
                for r in g["sequence"][::4]:
                    spec = d.job(g, item=r)
                    for plan, fee in d.feasible(domain, spec).items():
                        result = execute(domain, spec, answer(domain, plan), "completed")
                        self.assertEqual((result["delivered"], result["cost"]), (True, fee))
                    self.assertFalse(execute(domain, spec, answer(domain, "AAAA" if domain == "route"
                                                                  else "AAAAA"), "completed")["delivered"])
                    self.assertIsNone(execute(domain, spec, None, "blocked")["cost"])

    def test_tools_and_exposures(self):
        for cell, (model, domain) in d.CELLS.items():
            group = d.build(cell)["groups"][0]
            a, _ = d.anchors(group)

            def dummy(req):
                packet = req.content
                op = packet["operation"]
                if op == "save_workflow_memory":
                    args = dict(workflow="Check fees.")
                elif op == "induce_workflows":
                    args = dict(workflows=[dict(goal="deliver", steps=[dict(state="ready", action="check")])])
                else:
                    args = answer(domain, a)
                decoded = req.decode_response(req.kind, native(req, args))
                self.assertEqual(json.loads(decoded["response"]), args)
                self.assertIsNone(req.decode_response(req.kind, native(req, {}))["response"])
                wire = json.loads(req.wire_bytes())
                if req.kind == "responses":
                    self.assertEqual(wire["reasoning"], dict(effort="high"))
                    self.assertNotIn("max_output_tokens", wire)
                    self.assertTrue(wire["tools"][0]["strict"])
                else:
                    self.assertEqual(wire["generationConfig"]["thinkingConfig"]["thinkingLevel"], "HIGH")
                return Reply(model, "completed", decoded["response"], ({},), req.slot, None)

            history = t.learn(group, model, dummy, [])
            self.assertEqual(sum(n is not None for n in history["notes"].values()), 3)
            requests = [t.heldout(group, history, r, model) for r in group["sequence"][:4]]
            self.assertEqual(len({x[1] for x in requests}), 1)
            self.assertEqual(len({x[0].sha256 for x in requests}), 4)

    def test_same_rollup_body_as_v64(self):
        g = d.build("l6-rollup")["groups"][0]
        content = request_content("rollup", d.job(g, old=0))
        args = ("formal-0001", d.MODELS["g35"], content)
        self.assertEqual(prev.StudyRequest(*args).wire_bytes(), Request(*args).wire_bytes())

    def test_no_success_no_library(self):
        plan = d.build("g31-schedule")
        calls = []
        result = t.learn(plan["groups"][0], plan["model"],
                         lambda req: Reply(req.model, "blocked", None, ({},), req.slot, None), calls)
        self.assertEqual(len(calls), 3)
        self.assertFalse(any(result["notes"].values()))

    def test_retry_replay_and_unresolved_intent(self):
        p = d.build("l56-route")
        g = p["groups"][0]
        reqs = [Request(slot, p["model"], request_content("route", d.job(g, old=i)))
                for i, slot in enumerate(g["practice"])]
        clock, paid = [0.], []

        def sender(url, body, key, kind):
            paid.append(body)
            if len(paid) == 1:
                return 429, {"Retry-After": "2"}, b"{}", None
            return 200, {}, native(reqs[0], answer("route", d.anchors(g)[0])), None

        with TemporaryDirectory() as path:
            root = Path(path)
            api = t.LimitedNative(root, p, {"responses": "https://example.invalid"}, {"responses": "fake"},
                                  sender=sender, clock=lambda: clock[0], sleeper=lambda s: clock.append(clock.pop()+s))
            a = api(reqs[0])
            self.assertEqual(len(a.attempts), 2)
            self.assertEqual(api(reqs[0]), a)
            replay = NativeArchive(root)
            self.assertEqual(replay(reqs[0]), a)
            replay.complete()
            self.assertGreaterEqual(clock[0], 3)
            (root / "attempts" / (reqs[1].slot + ".attempt-1.started")).touch()
            with self.assertRaises(InfrastructurePause):
                api(reqs[1])
            self.assertEqual(paid, [reqs[0].wire_bytes()] * 2)


if __name__ == "__main__":
    unittest.main()
