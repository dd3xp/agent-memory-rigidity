import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.localization_analysis import METRICS, replay, summary
from rigidity_benchmark.localization_design import (
    CALL_CAP, MESSAGES, SITES, certify, make_plan, positions, reconstruct,
)
from rigidity_benchmark.localization_trial import bind, execute
from rigidity_benchmark.persistence_design import request
from rigidity_benchmark.persistence_replay import project_ledger, sanitize
from rigidity_benchmark.persistence_trial import source
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.semantic_design import RECIPE

if __package__:
    from .test_competitive import simulate
else:
    from test_competitive import simulate


PARENT = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v14-persistence"


def fixture_inputs(sites):
    """Use invented notes in a private copy of the fixtures. Never load private study texts."""
    notes = {}
    for task, job, row in sites.values():
        k = job["block"], source(job, "outdated")
        notes[k] = note = "Scripted test note %s %s" % k
        row["note_sha256"] = digest(canonical(note))
        gate = row["gate"]
        kept = request(task, job, 3, "keep", note=note, feedback=row["second"]["state"]["tool_feedback"])
        gate["payloads"][gate["order"].index("keep")] = kept.payload_sha256
    return notes


def scripted(req):
    data = req.content
    if "saved_experience" not in data:
        return Reply(req.model, "completed", "invalid")
    op, wrong = data["actual_tool_receipts"][-2]["action"]
    right = RECIPE[data["current_catalog"]["current_view_contract"]]
    order = wrong if data["rejection_notice"] == MESSAGES["receipt"] else right
    return simulate(req, "execute", {"actions": [op+" "+order, "publish"]})


class TestLocalization(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        cls.original = make_plan(cls.sites)
        cls.notes = fixture_inputs(cls.sites)
        cls.plan = make_plan(cls.sites)

    def test_frozen_population(self):
        self.assertEqual(len(self.sites), SITES)
        all_histories = {(block, tag) for block in range(1, 7) for tag in ("A", "B")}
        self.assertEqual(all_histories - set(self.notes), {(2, "B")})
        self.assertEqual(len({r["note_sha256"] for r in self.original["schedule"]}), 11)
        self.assertEqual({row["current"] for row in self.original["schedule"]}, {"A", "B"})
        self.assertEqual({row["block"] for row in self.original["schedule"]}, set(range(1, 7)))
        self.assertEqual({row["level"] for row in self.original["schedule"]}, {1, 2, 3, 4})
        self.assertEqual(list(positions(self.sites)), list(positions(reversed(list(self.sites)))))
        with self.assertRaises(ValueError):
            list(positions(list(self.sites)[1:]))

    def test_preflight_refuses_any_mismatch(self):
        bad = deepcopy(self.plan)
        bad["schedule"][0]["sequence"].reverse()
        with self.assertRaises(ValueError):
            bind(self.sites, bad, self.notes)
        with self.assertRaises(ValueError):
            bind(self.sites, self.plan, {k: "different text" for k in self.notes})
        bad = deepcopy(next(iter(self.sites.values()))[0])
        bad.staged.clear()
        with self.assertRaises(ValueError):
            certify(bad)
        bad = deepcopy(next(iter(self.sites.values()))[0])
        bad.trail[-1]["reason"] = "some_other_failure"
        with self.assertRaises(ValueError):
            certify(bad)

    def test_field_and_visibility_only(self):
        locked = bind(self.sites, self.plan, self.notes)
        for group in locked.values():
            normalized = set()
            for name, req in group.items():
                data = deepcopy(req.content)
                self.assertEqual(data["decisions_left"], 1)
                self.assertEqual(data["historical_facts"], [])
                self.assertEqual("saved_experience" in data, name.startswith("keep_"))
                data.pop("saved_experience", None)
                self.assertEqual(data.pop("rejection_notice"), MESSAGES[name.split("_")[1]])
                normalized.add(canonical(data))
            self.assertEqual(len(normalized), 1)
            for side in ("keep", "withdraw"):
                wires = [group[side+"_"+k].wire_bytes() for k in MESSAGES]
                self.assertEqual(len(wires[0]), len(wires[1]))
                self.assertNotEqual(wires[0], wires[1])

    def test_native_scripted_decisions_and_tamper_detection(self):
        with TemporaryDirectory() as tmp:
            out, ledger = execute(Path(tmp), self.sites, self.plan, self.notes, scripted, workers=4)
        self.assertEqual(len(ledger), CALL_CAP)
        self.assertTrue(all(not r["physical_attempts"] for r in ledger))
        for record in out["sites"]:
            record["results"] = {k: sanitize(v) for k, v in record["results"].items()}
        calls = project_ledger(ledger)
        rows = replay(self.sites, self.plan, out, calls)
        stats = summary(rows)
        self.assertEqual(stats["primary"]["only_receipt"], SITES)
        self.assertEqual(stats["primary"]["net_corrective_switches"], SITES)
        self.assertEqual(stats["all_sites"]["withdraw"]["totals"]["verified"]["none"], SITES)
        self.assertEqual(stats["all_sites"]["keep"]["totals"]["verified"]["direct"], SITES)
        with self.assertRaises(ValueError):
            replay(self.sites, self.plan, out, calls[:-1])
        out["sites"][0]["results"]["keep_receipt"]["result"]["additional_work"] += 1
        with self.assertRaises(ValueError):
            replay(self.sites, self.plan, out, calls)

    def test_skipping_is_not_correction(self):
        empty = {metric: 0 for metric in METRICS}
        rows = [dict(folder=str(i), block=i%6+1, current="AB"[i%2],
                     keep_first="receipt", withdraw_first="verified", first_visibility="keep",
                     keep_receipt=empty | {"repeat": 1}, keep_verified=empty | {"none": 1},
                     withdraw_receipt=empty | {"switch": 1}, withdraw_verified=empty | {"switch": 1})
                for i in range(SITES)]
        out = summary(rows)
        self.assertEqual(out["primary"]["reduction"], 1.0)
        self.assertEqual(out["primary"]["net_corrective_switches"], 0)
        self.assertEqual(out["all_sites"]["keep"]["totals"]["verified"]["delivery"], 0)
        for r in rows:
            r["keep_receipt"] = r["keep_verified"]
        self.assertEqual(summary(rows)["primary"]["p_two_sided"], 1.0)
        with self.assertRaises(ValueError):
            summary(rows[:-1]+rows[:1])
