from itertools import product
import json
import unittest
from types import SimpleNamespace

from rigidity_benchmark import distant_jobs as jobs
from rigidity_benchmark import distant_request as api
from rigidity_benchmark.openness47_trial import pair_digest
from rigidity_benchmark.rollup43_check import fixture


class SeventeenOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.family = jobs.family("native-boundary-zero-model")
        cls.old = cls.family["old"]
        cls.facts = [dict(job=j, accepted=True, cost=62, totals=None) for j in cls.old]
        cls.request = api.submit("sample", cls.old[0])
        cls.legal = next(iter(jobs.options(cls.old[0])))
        cls.args = {k: api.ORDERS[int(k in cls.legal)] for k in api.NAMES}

    def test_all_rows_required(self):
        body = json.loads(self.request.wire_bytes())
        decl, = body["tools"][0]["functionDeclarations"]
        self.assertEqual(decl["parameters"]["required"], list(api.NAMES))
        self.assertEqual(set(decl["parameters"]["properties"]), set(api.NAMES))
        reply = fixture(self.request, "publish_rollup", self.args)
        out = api.decide(self.request, reply, json.loads(reply.text))
        self.assertEqual((out["delivered"], out["cost"], out["operations"]), (True, 62, 17))
        self.assertEqual(len(out["charges"]), 17)
        for name, args, extra in [
            ("publish_rollup", {k: self.args[k] for k in api.NAMES[:7]}, ()),
            ("publish_rollup", dict(self.args, Q="other"), ()),
            ("publish_rollup", dict(self.args, R=api.ORDERS[0]), ()),
            ("save_workflow", self.args, ()),
            ("publish_rollup", self.args, [dict(text="mixed")]),
            ("publish_rollup", self.args, [dict(functionCall=dict(name="publish_rollup", args=self.args))])
        ]:
            self.assertIsNone(fixture(self.request, name, args, extra).text)

    def test_receipts_and_pairing(self):
        memory = api.remember("save", [dict(job=j, choices=self.args) for j in self.old])
        answer = fixture(memory, "save_workflow", dict(workflow="stored"))
        self.assertEqual(json.loads(answer.text), {"workflow": "stored"})
        self.assertNotIn("seven", memory.wire_bytes().decode().lower())
        for w in jobs.WIDTHS:
            item = jobs.heldout(self.family, (True, False), w, True, True)
            signatures = []
            for note in (None, "stored"):
                req = api.submit("turn", item, facts=self.facts, note=note)
                self.assertLess(len(req.wire_bytes()), 32768)
                signatures.append(pair_digest(req, self.facts, note))
            self.assertEqual(*signatures)
        with self.assertRaises(ValueError):
            api.submit("turn", item, previous={}, facts=self.facts)
        with self.assertRaises(ValueError):
            api.submit("turn", item, note="unpaired")

    def test_real_operations_match_numerical_oracle(self):
        for layout, changed, spread in product(jobs.LAYOUTS, (True, False), (True, False)):
            item = jobs.heldout(self.family, layout, 52, changed, spread)
            for choices, cost in jobs.options(item).items():
                bits = "".join(str(int(k in choices)) for k in api.NAMES)
                out = api.execute(item, bits, "submitted")
                self.assertEqual((out["cost"], out["delivered"]), (cost, True))
            wrong = api.execute(item, "0"*17, "submitted")
            self.assertFalse(wrong["delivered"])
            self.assertEqual(wrong["operations"], 17)
            self.assertGreater(wrong["cost"], 0)

    def test_terminal_semantics(self):
        for terminal in ("blocked", "invalid_tool", "output_limit"):
            out = api.decide(self.request, SimpleNamespace(status=terminal), None)
            self.assertFalse(out["delivered"])
            self.assertEqual(out["operations"], 0)
        with self.assertRaises(ValueError):
            api.decide(self.request, SimpleNamespace(status="unknown"), None)
