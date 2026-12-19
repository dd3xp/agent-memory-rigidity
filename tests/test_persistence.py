from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_design import instance
from rigidity_benchmark.competitive_episode import completion
from rigidity_benchmark.method_width import check
from rigidity_benchmark.persistence_design import (
    ARMS, CALL_CAP, LAST, SOURCE_CAP, open_design, prepare, request, slot,
)
from rigidity_benchmark.persistence_recovery import first_order, lock_pair, paired_reference
from rigidity_benchmark.semantic_design import RECIPE
from rigidity_benchmark.typed_tools import dispatch


class PersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)/"design"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)
        cls.jobs = {job["folder"]: job for job in cls.plan["schedule"]}

    def test_assignment_and_optional_branch_cap(self):
        seen = set()
        for job in self.jobs.values():
            seen.add(slot(job, 1))
            seen.update(slot(job, 2, arm) for arm in ARMS)
            seen.update(slot(job, 3, arm) for arm in ("bare", "aligned", *LAST))
        self.assertEqual(seen, {f"formal-{i:04d}" for i in range(SOURCE_CAP+1, CALL_CAP+1)})
        self.assertEqual(CALL_CAP, 678)
        self.assertEqual(len(self.jobs), 84)
        self.assertEqual(sum(j["blind_fallback"] for j in self.jobs.values()), 6)
        self.assertEqual(Counter(c["learned"] for c in self.design["learning"]), {"A": 12, "B": 12})

    def test_blind_observation_and_physical_controls(self):
        seen = {}
        counts = Counter()
        for c in self.design["evaluation"]:
            task = instance(self.root, c)
            job = self.jobs[c["folder"]]
            req = request(task, job, 1)
            self.assertNotIn("initial_legal_workspace_count", req.content["state"])
            self.assertNotIn("current_catalog", req.content)
            self.assertNotIn("saved_experience", req.content)
            self.assertEqual(seen.setdefault(c["block"], req.wire_bytes()), req.wire_bytes())
            with self.assertRaises(ValueError):
                request(task, job, 2, "aligned", note="fixture")
            counts.update(check(task))
            ops = {w["kind"] for w in task.catalog["verified_workspaces"]}
            self.assertEqual(len(ops), c["level"] if c["panel"] == "distinct" else 1)
            self.assertEqual(len(task.families), c["level"])
        self.assertEqual(len(set(seen.values())), 6)
        self.assertEqual(counts, dict(candidates=3648, delivered=456, repaired=456,
                                      incompatible=2736, inaccessible_files=888))

    def test_same_rejection_and_one_visibility_change(self):
        orders = set()
        for c in self.design["evaluation"]:
            t = instance(self.root, c)
            job = self.jobs[c["folder"]]
            feedback = dispatch(t, {"tool": "inspect_catalog"})
            req = request(t, job, 2, "outdated", note="fixture", feedback=feedback)
            opportunity = completion(t, 2)
            states = [dict(trace_position=0, catalog_known=False),
                      dict(trace_position=1, catalog_known=True, minimum=opportunity,
                           payload_sha256=req.payload_sha256)]
            self.assertIsNone(lock_pair(t, job, states, None, req, outdated_note="fixture")[1])
            right = RECIPE[c["contract"]]
            wrong = next(r for r in RECIPE.values() if r != right)
            w = c["anchor"]
            actions = [["read", w+"/0"], ["read", w+"/1"], ["materialize", wrong], ["publish"]]
            states[-1]["tool_feedback"] = dispatch(t, {"tool": "execute", "actions": actions})
            gate, pair = lock_pair(t, job, states, None, req, outdated_note="fixture")
            self.assertEqual(gate, "eligible")
            orders.add(pair.order)
            self.assertEqual(pair.rejected_order, wrong)
            self.assertNotIn("fixture", str(pair.checkpoint()))
            self.assertEqual(len(set(pair.checkpoint()["payloads"])), 2)
            for arm, last in zip(pair.order, pair.requests, strict=True):
                self.assertEqual(last.content.get("saved_experience"), "fixture" if arm == "keep" else None)
                self.assertEqual(last.content["actual_tool_receipts"], t.trail)
                self.assertEqual(last.content["decisions_left"], 1)
                copy = deepcopy(t)
                repeat = arm == "keep"
                out = copy.apply([["materialize", wrong if repeat else right], ["publish"]])
                self.assertEqual(first_order(out, wrong), "repeat" if repeat else "switch")
                self.assertEqual(copy.published, not repeat)
            with self.assertRaises(ValueError):
                lock_pair(t, job, states, None, req, outdated_note="different")
        self.assertEqual(orders, {LAST, LAST[::-1]})

    def test_exact_reference_includes_skips_and_all_ties(self):
        self.assertIsNone(paired_reference([])["reference"])
        self.assertEqual(first_order([], next(iter(RECIPE.values()))), "none")
        rows = [dict(folder=str(i), keep="repeat", withdraw="switch") for i in range(6)]
        rows.append(dict(folder="tie", keep="none", withdraw="none"))
        r = paired_reference(rows)
        self.assertEqual(r["difference"], 6/7)
        self.assertEqual(r["reference"]["p_two_sided"], 2/64)
        self.assertEqual(paired_reference(rows[-1:])["reference"]["p_two_sided"], 1)
        with self.assertRaises(ValueError):
            paired_reference(rows + rows)
        with self.assertRaises(ValueError):
            paired_reference([rows[0] | {"keep": "unresolved"}])
