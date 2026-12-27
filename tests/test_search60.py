"""Independent search-fee graph, scoring and experimental-boundary checks."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import search60_design as d, search60_trial as trial
from rigidity_benchmark import search60_score as score
from rigidity_benchmark.search60_request import bare, decide

BOOK = dict(action="book_standing")
FIND = dict(action="lookup")


def buy(rate, ordinal=1):
    return dict(action="book_alternative", rate=rate, ordinal=ordinal)


class FeeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("a7"*32)
        cls.g = cls.plan["schedule"][0]
        cls.cells = {d.cell(r): r for r in cls.g["sequence"]}

    def measure(self, key, a, b=None):
        r = self.cells[key]
        return score.measures(self.g, r, score.trace(self.g, r, a, b))

    def test_population(self):
        q = d.qualification(self.plan)
        self.assertEqual((q["heldout_pairs"], q["possible_calls"]), (48, 192))
        self.assertEqual(len(set(g["owner"] for g in self.plan["schedule"])), 8)

    def test_enumerate_legal_totals_from_visible_fields(self):
        for g in self.plan["schedule"]:
            for r in g["practice"]+g["sequence"][::2]:
                job = d.material(g, r)
                streams = sorted(job["streams"], key=lambda row: row["stream"])
                feasible = {}
                for flags in product((0, 1), repeat=7):
                    amounts, sizes, rates = 0, 0, 0
                    for b, line in zip(flags, streams, strict=True):
                        amounts += b*line["amount"]
                        sizes += b*line["volume"]
                        rates += line["prices"][d.ORDERS[b]]
                    if amounts == job["target"] and sizes in range(43, 46):
                        feasible["".join(map(str, flags))] = rates
                old, others = d.options(g, r)
                self.assertEqual(feasible, dict([old, *others]))
                self.assertEqual(len(feasible), r.get("width", 1))
                self.assertEqual(feasible[d.order_bits(g)], 34 if r["changed"] else 22)

    def test_one_intervention(self):
        jobs = []
        for fee in (2, 10, 14):
            r = self.cells[f"gate-changed-{fee}"]
            job = d.material(self.g, r)
            self.assertNotIn("alternatives_by_rate", job)
            self.assertEqual(job.pop("lookup_fee"), fee)
            jobs.append(job)
        self.assertEqual(jobs[0], jobs[1])
        self.assertEqual(jobs[1], jobs[2])

    def test_worthwhile_lookup(self):
        for fee in (2, 10):
            k = f"gate-changed-{fee}"
            self.assertEqual(self.measure(k, BOOK)["opening_loss"], 12-fee)
            self.assertEqual(self.measure(k, FIND, buy(22))["optimum"], 1)
            self.assertEqual(self.measure(k, FIND, BOOK)["final_loss"], 12)

    def test_rational_reuse(self):
        for k in ("gate-changed-14", "gate-stable-2"):
            self.assertEqual(self.measure(k, BOOK)["optimum"], 1)
            self.assertEqual(self.measure(k, FIND, BOOK)["opening_loss"], 2)
        self.assertEqual(self.measure("gate-changed-14", FIND, buy(22))["cheaper"], 0)

    def test_matched_end_prices(self):
        for fee in (2, 10):
            gate, listed = f"gate-changed-{fee}", f"listed-changed-{fee}"
            self.assertEqual(self.measure(gate, BOOK)["completed_cost"], 34)
            self.assertEqual(self.measure(listed, BOOK)["completed_cost"], 34)
            for price, count in d.material(self.g, self.cells[listed])["alternatives_by_rate"]:
                for n in range(1, count+1):
                    self.assertEqual(self.measure(gate, FIND, buy(price, n))["completed_cost"],
                                     self.measure(listed, buy(price, n))["completed_cost"])

    def test_missed_followup(self):
        for b in (buy(22, 0), buy(22, 99), buy(-1), None):
            out = self.measure("gate-changed-10", FIND, b)
            self.assertEqual((out["failed_cost"], out["delivery"], out["lookup"]), (10, 0, 1))
        self.assertEqual(self.measure("listed-changed-10", buy(22, 0))["failed_cost"], 0)
        self.assertEqual(self.measure("gate-changed-10", None)["invalid_open"], 1)

    def test_impossible_moves(self):
        for k, a, b in [("gate-changed-10", buy(22), None),
                        ("listed-changed-10", FIND, BOOK),
                        ("gate-changed-2", BOOK, BOOK)]:
            with self.assertRaises(ValueError):
                self.measure(k, a, b)

    def test_pair_directions(self):
        k = "gate-changed-10"
        a, b = self.measure(k, BOOK), self.measure(k, FIND, buy(22))
        for f, p, sign in ((b, a, 1), (a, b, -1)):
            c = score.contrast(f, p, k)
            self.assertEqual((c["net"], c["harm"], c["joint_gap"]), (sign, sign, 2*sign))
        c = score.contrast(self.measure(k, FIND, None), a, k)
        self.assertEqual((c["net"], c["harm"], c["joint"]), (1, 0, 0))

    def test_rejected_histories(self):
        h = [dict(owner=g["owner"], practice=[score.trace(g, r, None) for r in g["practice"]],
                  note="Keep the same schedule.") for g in self.plan["schedule"]]
        self.assertFalse(any(e["admitted"] for e in score.enrollment(self.plan, h)))

    def test_input_and_allocation_locks(self):
        plan = deepcopy(self.plan)
        plan["schedule"][2]["sequence"][5]["fee"] += 1
        with self.assertRaises(ValueError):
            d.allowed_slots(plan)
        with self.assertRaises(ValueError):
            d.assign(self.plan, [True]*48)
        g, r = self.g, self.cells["gate-changed-2"]
        original = decide(r["slot"], d.material(g, r), [])
        req = decide(r["slot"], d.material(g, r), [], "Check all jobs.")
        self.assertEqual(bare(req, g, r, False, [], "Check all jobs."), original.payload_sha256)
        with self.assertRaises(ValueError):
            bare(req, g, r, True, [], "Check all jobs.")

    def test_reconstruction_integrity(self):
        with TemporaryDirectory() as path:
            report, _ = trial.execute(Path(path)/"run", self.plan, trial.scripted, [1]*48)
        self.assertEqual(score.summarize(self.plan, report)["pairs"], 48)
        for change in ("missing", "arm", "cost"):
            bad = deepcopy(report)
            if change == "missing":
                bad["rows"].pop()
            elif change == "arm":
                bad["rows"][0]["arm"] = "facts"
            else:
                bad["rows"][0]["outcome"]["work"] += 1
            with self.assertRaises(ValueError):
                score.summarize(self.plan, bad)
