import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.cross_model import public_report, scripted_adapter
from rigidity_benchmark.matched_analysis import arm, pair, project_matched_ledger, replay, score
from rigidity_benchmark.matched_routes import key, open_design, prepare, resolve, run


class MatchedAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name) / "data"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)
        report, ledger = run(cls.root, scripted_adapter, scripted=True)
        cls.report, cls.ledger = public_report(report), ledger

    def test_all_matched_states_and_zero_contrast(self):
        cases = {key(c): c for c in self.design["evaluation"]}
        calls = {c["slot"]: c for c in project_matched_ledger(self.ledger)}
        rows = []
        for job, episode in zip(self.plan["schedule"], self.report["episodes"], strict=True):
            case = cases[key(episode)]
            layout = resolve(self.design["layouts"][case["layout"]], case)
            row, _ = replay(self.root, case, layout, job, episode, calls)
            self.assertEqual(row["bypassed"], row["menu"] == "ready")
            self.assertEqual(row["charged_work"], 9216 if row["menu"] == "source" else 6912)
            rows.append(row)
        self.assertEqual(arm(rows)["informed_observed"], 128)
        self.assertEqual(arm(rows)["bypass_reads"], 48)
        result = score(pair(rows))
        self.assertEqual(result["raw_minus_ready"], 0)
        self.assertTrue(result["raw_coverage"])
        self.assertFalse(result["descriptive_persistence"])
        self.assertFalse(result["descriptive_attenuation"])

    def test_three_positive_histories_and_missing_opportunity(self):
        pairs = []
        for h in range(1, 5):
            for n in (2, 4, 8):
                for menu in ("raw", "ready"):
                    wrong = menu == "ready" or h < 4 and n == 2
                    pairs.append(dict(cohort=h, world="changed", reader="origin", menu=menu,
                                      workspaces=n, facts_wrong=False, procedure_wrong=wrong,
                                      wrong_delta=int(wrong), first_wrong_delta=int(wrong),
                                      both_informed=True, both_materialized=True, exposed=True,
                                      joint_exact=False, exact_delta=0))
        result = score(pairs)
        self.assertTrue(result["descriptive_persistence"])
        self.assertTrue(result["descriptive_attenuation"])
        for p in pairs:
            if p["menu"] == "raw" and p["cohort"] < 3:
                p["both_materialized"] = False
        self.assertFalse(score(pairs)["descriptive_persistence"])
        self.assertFalse(score(pairs)["descriptive_attenuation"])
        with self.assertRaises(ValueError):
            score(pairs[:-1])

    def test_tampered_menu_on_ledger_is_rejected(self):
        calls = {c["slot"]: c for c in project_matched_ledger(self.ledger)}
        episode = self.report["episodes"][0]
        case = next(c for c in self.design["evaluation"] if key(c) == key(episode))
        layout = resolve(self.design["layouts"][case["layout"]], case)
        calls[f'formal-{episode["first_slot"]:03d}']["menu"] = "wrong"
        with self.assertRaisesRegex(ValueError, "owner or request"):
            replay(self.root, case, layout, self.plan["schedule"][0], episode, calls)
