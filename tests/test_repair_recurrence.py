"""Check the common-parent join and prespecified outcome definitions with synthetic v16 decisions."""
from copy import deepcopy
from pathlib import Path
import unittest

from rigidity_benchmark.repair_recurrence import counts, outcomes, summarize
from rigidity_benchmark.runner import load


class RepairRecurrence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        a, b, c = (root/name for name in ("release-v14-persistence", "release-v15-localization",
                                          "release-v16-repair-access"))
        cls.plan = load(c/"plan.json")
        cls.old = {e["folder"]: e for e in load(a/"result.json")["episodes"] if e["recovery"]["pair"]}
        specs = {e["folder"]: e for e in load(b/"plan.json")["schedule"]}
        cls.follow = {e["folder"]: (specs[e["folder"]], e["results"]) for e in load(b/"result.json")["sites"]}
        cls.rows = []
        for s in reversed(cls.plan["schedule"]):
            row = {k: s[k] for k in ("folder", "block", "current", "level", "panel")}
            row["history"] = s["note_sha256"][:12]
            row["keep_local"] = row["withdraw_local"] = dict(repeat=0, correct_delivery=0)
            row["keep_open"] = dict(repeat=1, correct_delivery=0)
            row["withdraw_open"] = dict(repeat=0, correct_delivery=1)
            cls.rows.append(row)

    def test_same_site_is_counted_once(self):
        joined = list(outcomes(self.plan, self.old, self.follow, self.rows))
        summary = summarize(joined)
        self.assertEqual(summary["sites"], 54)
        self.assertEqual(summary["histories"], 11)
        self.assertEqual(summary["keep_to_withdraw"]["open"]["repeat"]["correct"], 54)
        self.assertEqual(summary["keep_to_withdraw"]["local"]["other"]["other"], 54)
        strata = summary["by_previous_keep_repeats"]
        self.assertEqual(sum(g["sites"] for g in strata.values()), 54)
        observed = counts(joined, "keep")["repeat_frequency"]
        self.assertEqual([observed[str(i+1)] for i in range(4)], [g["sites"] for g in strata.values()])

    def test_misaligned_ids_or_replaced_parent_fail(self):
        for k in ("context_sha256", "parent_sha256", "note_sha256", "staged_sha256"):
            plan = deepcopy(self.plan)
            plan["schedule"][0][k] = "0"*64
            with self.assertRaises(ValueError):
                list(outcomes(plan, self.old, self.follow, self.rows))
        with self.assertRaises(ValueError):
            list(outcomes(self.plan, self.old, self.follow, self.rows[1:]+self.rows[1:2]))
