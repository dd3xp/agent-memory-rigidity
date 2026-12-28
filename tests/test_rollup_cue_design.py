"""Synthetic allocation and exposure tests. No provider input or network."""

from collections import Counter
from copy import deepcopy
import json
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.awm64_design import build
from rigidity_benchmark import rollup_cue_design as d
from rigidity_benchmark.rollup_relabel import presentation
from rigidity_benchmark import openness47_design as h


def histories(groups):
    return [dict(owner=g["owner"], old=[dict(delivered=True, cost=22, totals={})]*2,
                 notes=dict(facts=None, procedure="test note", awm_rule={"workflows": ["example"]}))
            for g in groups]


class AssignmentTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = "b"*64
        cls.groups = build(cls.seed)["main35"]
        cls.memories = histories(cls.groups)

    def test_round_balance_for_many_draws(self):
        for i in range(16):
            seed = f"{i:064x}"
            roster = d.allocate(seed)
            self.assertEqual(roster, d.allocate(seed))
            cells = list(d.assignment(roster))
            self.assertEqual(len(set(s for s, *_ in cells)), 768)
            self.assertEqual(len(set((w, c, a) for _, w, c, a in cells)), 768)
            self.assertEqual(set(Counter(a for *_, a in cells).values()), {256})
        self.assertNotEqual(d.allocate("a"*64), d.allocate(self.seed))

    def test_changed_order_or_history_rejected(self):
        blocks = d.allocate(self.seed)
        blocks[0]["owner"] = blocks[1]["owner"]
        with self.assertRaises(ValueError):
            d.qualify(blocks)
        with self.assertRaises(ValueError):
            d.freeze(self.groups, self.memories, self.seed, "0"*64)
        bad = deepcopy(self.memories)
        bad[0]["notes"]["procedure"] = None
        with self.assertRaises(ValueError):
            d.freeze(self.groups, bad, self.seed, digest(canonical(bad)))

    def test_exact_intervention_without_altering_past(self):
        past = digest(canonical(self.memories))
        info, inputs = d.freeze(self.groups, self.memories, self.seed, past)
        self.assertEqual(info["count"], len(inputs))
        assignments = list(d.assignment(d.allocate(self.seed)))
        for req, (slot, owner, cell, arm) in zip(inputs, assignments, strict=True):
            data = json.loads(json.loads(req.wire_bytes())["contents"][0]["parts"][0]["text"])
            change, n, p = cell
            group = self.groups[owner-1]
            job = h.task(group, item=dict(width=2, changed=change))
            self.assertEqual(data["job"], presentation(group, job, n, p))
            self.assertEqual(req.slot, slot)
            self.assertEqual(data.get("saved_experience"), self.memories[owner-1]["notes"][arm])
            self.assertEqual([row["job"] for row in data["historical_facts"]],
                             [h.task(group, old=i) for i in range(2)])
        self.assertEqual(digest(canonical(self.memories)), past)
