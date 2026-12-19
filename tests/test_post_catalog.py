"""No model calls. Check timing, independent branches, and every planned catalog pair."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_design import identity, instance
from rigidity_benchmark.post_catalog import Trial, baseline, check_pair, run
from rigidity_benchmark.post_catalog_design import CALL_CAP, allowed_slots, open_design, prepare
from rigidity_benchmark.semantic_design import RECIPE
if __package__:
    from .test_competitive import scripted_adapter, simulate
else:
    from test_competitive import scripted_adapter, simulate


def one_extra_turn(req):
    """Stage both inputs, then check for note withdrawal and finish."""
    c = req.content
    if req.memory or not c.get("release", "").endswith("-3") or "current_catalog" not in c:
        return scripted_adapter(req)
    catalog = c["current_catalog"]
    pick = min(catalog["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    if c["decisions_left"] == 2:
        actions = ["read " + a["artifact"] for a in pick["artifacts"]]
    else:
        if "saved_experience" in c:
            raise ValueError("Note visible after the intervention")
        actions = [pick["kind"] + " " + RECIPE[catalog["current_view_contract"]], "publish"]
    return simulate(req, "execute", {"actions": actions})


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name) / "study"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)
        cls.cases = {identity(c): c for c in cls.design["evaluation"]}

    def trial(self, *, first=True, note="Test note."):
        job = self.plan["schedule"][0] | {"note_first": first}
        h = {"facts": [], "memory": note, "facts_sha256": "test", "memory_sha256": "test"}
        return Trial(instance(self.root, self.cases[identity(job)]), h, job)

    def test_scope_and_barriers(self):
        self.assertEqual(CALL_CAP, 752)
        self.assertEqual(len(allowed_slots(self.plan)), 752)
        self.assertEqual(len(self.plan["release_digests"]), 64)
        self.assertEqual(len(self.cases), 128)
        self.assertEqual(sorted(c["anchor"] for c in self.design["learning"] if c["release"] == 1),
                         sorted([f"w{i}" for i in range(8)] * 2))
        turns = []

        def adapter(req):
            if not req.memory and req.content["release"].endswith("-3"):
                turns.append(req.content["decisions_left"])
                if turns[-1] < 3:
                    self.assertTrue((self.root / "inspection-gates.json").is_file())
            return one_extra_turn(req)

        report, audit = run(self.root, adapter, scripted=True)
        self.assertEqual(turns, [3]*128 + [2]*256 + [1]*256)
        self.assertEqual(report["eligible_pairs"], 128)
        self.assertEqual(len(audit), 720)
        self.assertEqual(report["physical_model_requests"], 0)
        for e in report["episodes"]:
            for c in e["continuations"].values():
                self.assertFalse(c["immediate"])
                self.assertTrue(c["result"]["exact"])
                self.assertEqual(c["second_end"], 3)
                self.assertEqual(c["states"][1]["trace_position"], c["second_end"])

    def test_note_only_on_second_decision(self):
        for first in (True, False):
            with self.subTest(first=first):
                t, seen, checkpoints = self.trial(first=first), [], []

                def adapter(req):
                    seen.append(req.content.get("saved_experience"))
                    return one_extra_turn(req)

                t.lock(adapter, checkpoints.append)
                t.compare(adapter)
                row, audit = t.finish(adapter)
                order = ["procedure", "facts"] if first else ["facts", "procedure"]
                self.assertEqual(seen, [None, *["Test note." if a == "procedure" else None for a in order],
                                        None, None])
                self.assertEqual([a["arm"] for a in audit], ["prefix"] + order + order)
                self.assertEqual(checkpoints, [row["gate"]])
                self.assertEqual(check_pair(t.requests, "Test note."), row["gate"]["common_content_sha256"])
                self.assertEqual(len(row["prefix"]["trace"]), 1)
                self.assertEqual(row["prefix"]["charged_work"], 768)
                self.assertTrue(baseline(row)["exact"])

    def test_single_branch_success_does_not_leak_into_delayed_branch(self):
        t = self.trial()

        def selective(req):
            return scripted_adapter(req) if "saved_experience" in req.content else one_extra_turn(req)

        t.lock(selective, lambda _: None)
        t.compare(selective)
        row, calls = t.finish(selective)
        self.assertEqual([a["arm"] for a in calls], ["prefix", "procedure", "facts", "facts"])
        self.assertTrue(row["continuations"]["procedure"]["immediate"])
        self.assertFalse(row["continuations"]["facts"]["immediate"])
        self.assertTrue(baseline(row)["exact"])

    def test_missing_note_preserves_assignment(self):
        t = self.trial(note=None)
        t.lock(scripted_adapter, lambda _: None)
        t.compare(scripted_adapter)
        row, _ = t.finish(scripted_adapter)
        self.assertEqual(len(row["continuations"]), 2)
        self.assertEqual(len(set(row["gate"]["payloads"].values())), 1)
        self.assertFalse(row["memory_available"])

    def test_skipped_initial_inspection_cannot_enter_afterwards(self):
        t = self.trial()
        t.lock(lambda req: simulate(req, "execute", {"actions": ["read w0/0"]}), lambda _: None)
        self.assertEqual(t.gate["gate"], "no_inspection")
        t.compare(scripted_adapter)
        row, calls = t.finish(scripted_adapter)
        self.assertEqual([a["arm"] for a in calls], ["prefix", "facts", "facts"])
        self.assertEqual(list(row["continuations"]), ["facts"])

    def test_detect_unlocked_duplicate_or_altered_request(self):
        t = self.trial()
        with self.assertRaises(ValueError):
            t.compare(scripted_adapter)
        t.lock(scripted_adapter, lambda _: None)
        with self.assertRaises(ValueError):
            t.lock(scripted_adapter, lambda _: None)
        bad = deepcopy(t.requests)
        bad["procedure"].content["decisions_left"] = 1
        with self.assertRaises(ValueError):
            check_pair(bad, "Test note.")
        t.requests["procedure"].content["decisions_left"] = 0
        with self.assertRaises(ValueError):
            t.compare(scripted_adapter)
