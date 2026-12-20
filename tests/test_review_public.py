from copy import deepcopy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.review_design import make_plan, reconstruct
from rigidity_benchmark.review_public import decisions, project, reconstruct_rows, strata
from rigidity_benchmark.review_score import replay, summary
from rigidity_benchmark.review_trial import execute
from rigidity_benchmark.runner import Reply

if __package__:
    from .test_review import PARENT, controlled, simulate
else:
    from test_review import PARENT, controlled, simulate


def mixed(req):
    data = req.content
    if "saved_experience" not in data:
        return controlled(req)
    if data["prepublication_check"] == "withheld":
        return Reply(req.model, "completed", "invalid")
    if data["prepublication_check"] == "verified":
        return simulate(req, "execute", {"actions": ["publish"]})
    order = data["state"]["recipe"]
    return simulate(req, "execute", {"actions": ["materialize "+order, "publish"]})


class TestPublicReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        notes = {}
        for task, job, data in cls.sites.values():
            k = job["block"], job["learned"]
            notes[k] = "Private fixture %s %s" % k
            data["note_sha256"] = digest(canonical(notes[k]))
        cls.plan = make_plan(cls.sites)
        report, calls = execute(Path(tmp.name)/"suite", cls.sites, cls.plan, notes, mixed, workers=2)
        cls.original = replay(cls.sites, cls.plan, report, calls)
        cls.public, cls.ledger = project(cls.plan, report, calls)

    def test_trajectory_and_cost_from_codes(self):
        rows, report = reconstruct_rows(self.sites, self.plan, self.public, self.ledger)
        self.assertEqual(rows, self.original)
        records = list(decisions(self.sites, self.plan, report, rows))
        self.assertEqual(len(records), 444)
        effects = strata(rows, records, self.ledger)
        self.assertEqual(effects["groups"]["stable"]["n"], 55)
        self.assertEqual(effects["groups"]["changed_correct"]["n"], 1)
        self.assertEqual(effects["profiles"]["wrong/keep/shown"]["failed_work"], 256*55)
        self.assertEqual(effects["profiles"]["wrong/keep/shown"]["paths"], {"wrong_then_failed": 55})
        self.assertEqual(effects["profiles"]["wrong/keep/masked"]["paths"], {"failed_no_operation": 55})
        self.assertEqual(summary(rows)["primary"]["p_two_sided"], 1)
        self.assertNotIn(b"Private fixture", canonical([self.public, self.ledger]))

    def test_reversed_coding_breaks_proof(self):
        changed = deepcopy(self.public)
        changed["records"][0]["codes"] = [1, 2]
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, changed, self.ledger)

    def test_usage_cannot_move(self):
        changed = deepcopy(self.ledger)
        changed[0]["physical_attempts"].append({"status": "unknown"})
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, self.public, changed)

    def test_order_cannot_move(self):
        changed = deepcopy(self.ledger)
        changed[2], changed[3] = changed[3], changed[2]
        with self.assertRaises(ValueError):
            reconstruct_rows(self.sites, self.plan, self.public, changed)
