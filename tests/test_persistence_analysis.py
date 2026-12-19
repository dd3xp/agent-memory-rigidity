"""Negative controls and public reconstruction of the registered recovery analysis."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.persistence_analysis import analyze
from rigidity_benchmark.persistence_design import MENU, open_design, prepare
from rigidity_benchmark.persistence_replay import project_ledger, projection, reconstruct
from rigidity_benchmark.persistence_score import repair_summary, sensitivity, width
from rigidity_benchmark.persistence_trial import run
if __package__:
    from .test_persistence_trial import maximum_adapter
else:
    from test_persistence_trial import maximum_adapter


class PublicPersistence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"fixture"
            prepare(root)
            cls.graphs, cls.plan = open_design(root)
            report, audit = run(root, maximum_adapter, workers=4, scripted=True)
            cls.public, cls.ledger = projection(report), project_ledger(audit)

    def test_all_edges_and_work(self):
        reconstruct(self.public, self.graphs, self.plan, self.ledger)
        s, rows, pairs = analyze(self.public, self.graphs)
        self.assertEqual(len(rows), 84)
        self.assertEqual(len(pairs), 84)
        self.assertEqual(s["primary"]["net_switch_to_repeat"], 84)
        self.assertEqual(s["primary"]["difference"], 1)
        self.assertEqual(s["primary"]["delivery_change"], -1)
        self.assertEqual(s["primary"]["work_change"], 0)
        self.assertEqual(s["work"]["blind"], 6*768)
        self.assertEqual(s["work"]["keep"], 84*256)
        self.assertEqual(s["work"]["total"], 1761792)
        self.assertFalse(s["widths"]["outdated"]["crossover"])

    def test_changed_fork_is_not_valid_evidence(self):
        copy = deepcopy(self.public)
        copy["episodes"][0]["branches"]["outdated"]["finals"]["keep"]["result"]["additional_work"] = 0
        with self.assertRaisesRegex(ValueError, "edge cost"):
            reconstruct(copy, self.graphs, self.plan, self.ledger)

    def test_missing_branch_is_not_a_zero(self):
        copy = deepcopy(self.public)
        del copy["episodes"][0]["branches"]["outdated"]["finals"]["withdraw"]
        with self.assertRaisesRegex(ValueError, "final branch"):
            reconstruct(copy, self.graphs, self.plan, self.ledger)


def row(i, block, withdraw, keep):
    return dict(folder=str(i), block=block, current="A", first="keep", withdraw=withdraw, keep=keep,
                withdraw_delivered=0, keep_delivered=0, withdraw_work=0, keep_work=0,
                withdraw_actions=0, keep_actions=0)


class PersistenceEstimands(unittest.TestCase):
    def test_opposite_effect_and_no_action(self):
        rows = [row(1, 1, "repeat", "switch"), row(2, 1, "repeat", "none"), row(3, 2, "none", "none")]
        p = repair_summary(rows)
        self.assertEqual(p["net_switch_to_repeat"], -1)
        self.assertEqual(p["reference"]["p_two_sided"], 0.5)
        self.assertAlmostEqual(p["difference"], -2/3)
        self.assertEqual(sensitivity(rows)["equal_block_difference"], -0.5)
        self.assertEqual(sensitivity(rows)["nonempty"], 2)
        self.assertIsNone(repair_summary([])["difference"])
        self.assertIsNone(repair_summary([])["reference"])
        self.assertIsNone(width([], "aligned")["crossover"])

    def test_no_false_threshold_from_missing_or_duplicate_menus(self):
        def obs(ok):
            return dict(first="correct", workspace="w2", method="materialize", immediate=ok,
                        delivered=ok, immediate_work=0, work=0, minimum_actions=None)
        rows = [dict(block=1, panel=p, level=k, bare=obs(k > 2), outdated=obs(k <= 2)) for p, k in MENU]
        self.assertFalse(width(rows, "outdated")["crossover"])
        for r in rows:
            if r["panel"] == "copies":
                r["outdated"] = r["bare"]
        self.assertTrue(width(rows, "outdated")["crossover"])
        extra = [r | {"block": 2} for r in rows[1:]]
        self.assertEqual(width(rows + extra, "outdated")["complete_blocks"], [1])
        self.assertIsNone(width(extra, "outdated")["contrast"])
