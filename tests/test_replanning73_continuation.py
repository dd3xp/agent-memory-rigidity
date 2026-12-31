"""No network. Exercise the frozen window and two distinct service failure paths."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import replanning73_continuation as c
from rigidity_benchmark import replanning73_design as d
from rigidity_benchmark import replanning73_trial as t
from test_replanning73 import fixture, native
from test_replanning73_interruption import stream


class ContinuationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan = d.build(c.gap.CELL)
        model = plan["model"]
        groups = plan["groups"]
        histories = [t.original.learn(g, model, lambda q: fixture(c.gap.CELL, q), []) for g in groups]
        cls.frozen = t.freeze(plan, histories)["requests"]
        full = {r["slot"]: t.packet(g, h, r, model)
                for g, h in zip(groups, histories, strict=True) for r in g["sequence"]}
        cls.sent = set(d.slots(plan)) - set(list(full)[698:])
        cls.terminal = cls.sent - {c.gap.GAP}
        cls.inputs = {s: full[s] for s in c.select(plan, cls.frozen, cls.sent, cls.terminal)}
        cls.original = full[c.gap.GAP]

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.calls = []

    def transport(self, responses):
        def send(url, body, key, kind):
            self.calls.append(body)
            return 200, {}, next(responses), None
        return c.SuffixTransport(self.root / "rpc", self.plan, self.inputs,
                                 {"responses": "unused"}, {"responses": "fixture"}, sender=send)

    def test_boundary_and_cap(self):
        self.assertEqual(len(self.inputs), 838)
        self.assertRaises(ValueError, c.select, self.plan, self.frozen, self.sent | {next(iter(self.inputs))},
                          self.terminal)
        live = self.transport(iter(()))
        self.assertEqual(live.spent, 891)
        self.assertRaises(ValueError, live, self.original)
        live.spent = d.PHYSICAL
        self.assertRaises(t.InfrastructurePause, live, next(iter(self.inputs.values())))
        self.assertFalse(self.calls)
        self.assertRaises(ValueError, self.transport, iter(()))

    def test_drop_then_distinct_future_slot(self):
        inputs = list(self.inputs.values())
        good = native(inputs[1], json.loads(fixture(c.gap.CELL, inputs[1]).text))
        live = self.transport(iter([stream(), good, stream(), stream()]))
        self.assertRaises(t.InfrastructurePause, c.run, self.root, self.plan, self.inputs, live)
        self.assertEqual(self.calls, [q.wire_bytes() for q in inputs[:4]])
        self.assertEqual(live.spent, 895)
        self.assertEqual([p.stem for p in (live.root / "results").iterdir()], [inputs[1].slot])
        marker = json.loads((self.root / "suite" / (inputs[0].slot + ".json")).read_bytes())
        self.assertEqual(marker["status"], "unknown")
        self.assertNotIn("result", marker)
        self.assertIsNone(marker["usage"])

    def test_unclassified_stream_stops(self):
        live = self.transport(iter([stream(dict(usage={"input_tokens": 1}))]))
        self.assertRaises(ValueError, c.run, self.root, self.plan, self.inputs, live)
        self.assertEqual(len(self.calls), 1)

    def test_full_offline_window_with_one_gap(self):
        def replies():
            for i, req in enumerate(self.inputs.values()):
                yield stream() if i == 2 else native(req, json.loads(fixture(c.gap.CELL, req).text))

        out = c.run(self.root, self.plan, self.inputs, self.transport(replies()))
        self.assertEqual(out["physical"], 838)
        self.assertEqual(len(out["rows"]), 837)
        self.assertEqual(c.verify(self.root, self.plan, self.inputs), out)
        self.assertEqual(len(self.calls), 838)
