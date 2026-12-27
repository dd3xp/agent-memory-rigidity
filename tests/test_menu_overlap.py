"""Adversarial synthetic paths and arithmetic on previously published aggregates."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark import advance62_design as design, advance62_paths as paths
from rigidity_benchmark import advance62_score as score, advance62_trial as trial
from rigidity_benchmark import menu_overlap as study
from rigidity_benchmark.inspection_ledger import ledger
from tests.test_advance62_paths import make


class Tables(unittest.TestCase):
    def test_all_binary_vectors_through_seven(self):
        for n in range(8):
            feasible = {}
            for pairs in product(((0, 0), (1, 0), (0, 1), (1, 1)), repeat=n):
                a, b = (sum(p[i] for p in pairs) for i in range(2))
                feasible.setdefault((a, b), set()).add(
                    tuple(pairs.count(x) for x in ((1, 1), (1, 0), (0, 1), (0, 0))))
            for (a, b), expected in feasible.items():
                self.assertEqual({tuple(t.values()) for t in study.tables(n, a, b)}, expected)

    def test_bad_margins(self):
        for values in ((8, 9, 3), (8, True, 0), (3, -1, 1), (3, 1, 0.5)):
            with self.assertRaises(ValueError):
                study.tables(*values)

    def test_menu_effect_is_not_a_uniform_price_change(self):
        g = study.graph_change()
        self.assertEqual(g["saving_counts"], {"0": 56, "14": 14, "28": 2})
        self.assertEqual(g["paths"], 72)
        self.assertEqual(g["best"], {"inspect": 64, "waive": 68})
        self.assertTrue(g["same_unique_finish_per_branch"])

    def test_keep_unavailable_decisions_distinct_from_zero(self):
        s = study.summary(0)
        rows = s["conditions"]
        self.assertEqual([len(y) for y in rows.values()], [6, 4, 5])
        self.assertIsNone(rows["v60"]["listed-changed-2"]["checks"])
        self.assertIsNone(rows["v62"]["B4"]["opening"])
        self.assertEqual(rows["v62"]["B10"]["checks"], [0, 0])
        self.assertEqual(rows["v60"]["gate-changed-14"]["excess"], -2)
        self.assertEqual(rows["v60"]["gate-changed-2"]["excess"], 40)

    def test_equal_totals_different_steps(self):
        v60, v61, v62, _ = study.inputs()
        rows = ledger(v60, v61, v62)
        result = [(x["opening"], x["second"], x["final"], x["excess"]) for x in
                  (rows["v61"]["free-4"], rows["v61"]["assigned-4"], rows["v62"]["A4"])]
        self.assertEqual(result, [(-4, 8, 0, 4), (None, 20, -8, 12), (None, 12, 0, 12)])

    def test_reject_mismatched_bill(self):
        s, t, u, _ = study.inputs()
        t["cells"]["free-10"]["facts"]["completed_cost"] += 2
        with self.assertRaises(ValueError):
            ledger(s, t, u)

    def test_reject_missing_pair(self):
        s, t, u, _ = study.inputs()
        s["cells"]["gate-stable-2"]["pairs"]["joint"] -= 1
        with self.assertRaises(ValueError):
            ledger(s, t, u)

    def test_public_arithmetic_rejects_infeasible_or_extra_data(self):
        for count in (4, -1, None, False):
            with self.assertRaises(ValueError):
                study.summary(count)
        x = study.summary(2)
        x["extra"] = 2
        with self.assertRaises(ValueError):
            study.verify(x)
        x = study.summary(2)
        x["overlap"]["linked"]["A_only"] += 1
        with self.assertRaises(ValueError):
            study.verify(x)


class SyntheticRejoin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("a6"*32)
        with TemporaryDirectory() as tmp:
            cls.artificial, _ = trial.execute(Path(tmp)/"run", cls.plan, trial.scripted, [1, 0]*20)
        _, _, cls.main, cls.extra = study.inputs()

    def fixture(self, k):
        simulated = deepcopy(self.artificial)
        left = {1, 2, 3}
        right = set(range(1, k+1)) | set(range(4, 7-k))
        for row in simulated["rows"]:
            cell = row["cell"]
            paid = row["paid"]
            missed = row["owner"] in (left if cell == "A4" else right)
            inspect = row["lost"] == 4 and (row["arm"] == "facts" or not missed)
            make(row, inspect, (paid, 1 if inspect else paid))
        return simulated

    def test_identical_full_releases_allow_every_intersection(self):
        for k in range(4):
            with self.subTest(k=k):
                report = self.fixture(k)
                scores = score.summarize(self.plan, report)
                more = paths.aggregate(self.plan, report, scores)
                self.assertEqual(scores, self.main)
                self.assertEqual(more, self.extra)
                both = study.linked_count(self.plan, report, scores, more)
                self.assertEqual(both, k)
                linked = study.summary(both)["overlap"]
                self.assertEqual(linked["switches"], 2*(3-k))
                self.assertEqual(linked["linked"]["neither"], 2+k)

    def test_incomplete_is_not_no_change(self):
        report = self.fixture(2)
        row = next(r for r in report["rows"] if r["cell"] == "A4")
        make(row, False)
        scores = score.summarize(self.plan, report)
        more = paths.aggregate(self.plan, report, scores)
        with self.assertRaises(ValueError):
            study.linked_count(self.plan, report, scores, more)
        with self.assertRaises(ValueError):
            study.projection(scores, more, 2)

    def test_confirmed_switch_without_extra_cost_is_excluded(self):
        report = self.fixture(2)
        pair = {r["arm"]: r for r in report["rows"] if r["owner"] == 1 and r["cell"] == "A4"}
        make(pair["facts"], True, (0, 0))
        for arm in ("facts", "procedure"):
            c = paths.decode("A4", pair[arm]["outcome"])
            self.assertEqual(c.paid, 72 if arm == "facts" else 68)
        self.assertFalse(study.from_invoices({k: paths.decode("A4", v["outcome"]) for k, v in pair.items()}))
        self.assertFalse(study.from_primary({k: score.measures(v, v["outcome"]) for k, v in pair.items()}))

    def test_independent_join_respects_slot_and_owner(self):
        report = self.fixture(1)
        report["rows"].reverse()
        original = paths.rejoin(self.plan, self.fixture(1))
        self.assertEqual(original, paths.rejoin(self.plan, report))
        report["rows"][0]["owner"] = 99
        with self.assertRaises(ValueError):
            paths.rejoin(self.plan, report)

    def test_do_not_accept_different_prepaid_profiles(self):
        report = self.fixture(1)
        row = next(r for r in report["rows"] if r["cell"] == "C4" and
                   r["arm"] == "procedure" and r["owner"] == 1)
        make(row, True, (7, 1))
        s = score.summarize(self.plan, report)
        more = paths.aggregate(self.plan, report, s)
        with self.assertRaises(ValueError):
            study.linked_count(self.plan, report, s, more)
        with self.assertRaises(ValueError):
            study.projection(s, more, 1)


if __name__ == "__main__":
    unittest.main()
