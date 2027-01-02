from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from research import breadth80_cohort as cohort


class PrefixTests(TestCase):
    def test_route_counts_each_prefix_only_when_extendable(self):
        arcs = ["SA", "AB", "AC", "BD", "CD", "DE", "ET", "SF", "FG"]
        job = dict(layers=[["A", "F"], ["B", "C", "G"], ["D"], ["E"]],
                   arcs=[[a, b, 5, 3] for a, b in arcs], limit=1)
        self.assertEqual(cohort.breadth("route", job), 1 + 2 + 2 + 2)
        job["arcs"].reverse()
        job["limit"] = 90
        self.assertEqual(cohort.breadth("route", job), 7)

    def test_schedule_counts_precedence_violations_but_never_repeated_jobs(self):
        jobs = list("ABCDE")
        rows = [[i, j, 8, 5] for i in range(1, 6) for j in jobs]
        job = dict(jobs=jobs, offers=rows, before=[["A", "B"]], limit=2)
        self.assertEqual(cohort.breadth("schedule", job), 5 + 20 + 60 + 120)
        job["before"] = []
        self.assertEqual(cohort.breadth("schedule", job), 205)

    def test_independent_count_checks_all_six_tables(self):
        arcs = ["S" + s for s in "ABC"] + [s + z for s in "ABC" for z in "DE"]
        arcs += ["DF", "EF", "FG", "GT", "FH", "HT"]
        arcs.remove("BD")
        job = dict(layers=[list("ABC"), list("DE"), ["F"], list("GH")],
                   arcs=[[a, b, 5, 3] for a, b in arcs], limit=80)
        self.assertEqual(cohort.breadth("route", job), 23)
        panel = dict(practice=[job, job], tests=[[job, job], [job, deepcopy(job)]])
        cohort.verify_breadth("route", panel, 23)
        panel["tests"][1][1]["arcs"].pop()
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            cohort.verify_breadth("route", panel, 23)

    def test_exclusions_are_cumulative(self):
        for d, expected in (("route", 6316), ("schedule", 4954)):
            blocked = cohort.exclusions(d)
            self.assertEqual(len(blocked), expected)
            self.assertTrue(cohort.prior_exclusions(d) < blocked)

    @patch.object(cohort, "validate_base")
    @patch.object(cohort, "verify_breadth")
    def test_no_early_quota_rejections(self, independent, base):
        rows = [dict(candidate=i+1, width=22+i//16, family={}) for i in range(64)]
        batch = dict(domain="route", sample=rows, rejections=[])
        cohort.validate(batch, {})
        self.assertEqual(independent.call_count, 64)
        for row in rows:
            row["candidate"] += 1
        batch["rejections"].append(dict(candidate=1, width=22, detail="quota", reason="bounds"))
        with self.assertRaisesRegex(ValueError, "skipped"):
            cohort.validate(batch, {})
