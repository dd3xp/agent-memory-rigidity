from collections import Counter
from copy import deepcopy
from itertools import combinations, product
import unittest

from rigidity_benchmark import distant_jobs as jobs


class MatchedHistoryTest(unittest.TestCase):
    def test_old_is_unique_for_all_layouts(self):
        for i in range(5):
            group = jobs.family("historical-test-%d" % i)
            self.assertEqual(jobs.family("historical-test-%d" % i), group)
            self.assertEqual(jobs.qualify(group), dict(practice_jobs=2, counterfactuals=64, candidate_winners=2))
            for old in group["old"]:
                visits = [tuple(r["stream"] for r in trio) for trio in combinations(old["streams"], 3)
                          if sum(r["amount"] for r in trio) == old["target"]
                          and abs(sum(r["volume"] for r in trio)-old["center"]) <= old["tolerance"]]
                self.assertEqual(len(visits), 1)
                self.assertEqual(jobs.options(old), {frozenset(visits[0]): 62})

    def test_winner_hidden_by_one_volume_even_with_fixed_history(self):
        group = jobs.family("one-column-test")
        before = deepcopy(group)
        for width, spread in product(jobs.WIDTHS, [False, True]):
            votes = Counter()
            for layout in jobs.LAYOUTS:
                item = jobs.heldout(group, layout, width, True, spread)
                best, = jobs.geometry.minima(jobs.options(item))
                self.assertEqual(len(jobs.geometry.minima(jobs.options(item, False))), 2)
                for row in item["streams"]:
                    votes[row["stream"], row["volume"], best] += 1
            for stream, v, _ in votes:
                counts = [votes[k] for k in votes if k[:2] == (stream, v)]
                self.assertEqual(len(counts), 2)
                self.assertEqual(counts[0], counts[1])
        self.assertEqual(group, before)

    def test_fail_closed_on_changed_history_or_width(self):
        for field in ("center", "tolerance", "target"):
            broken = jobs.family("historical-drift")
            broken["old"][0][field] += 1
            with self.assertRaises(ValueError):
                jobs.qualify(broken)
        group = jobs.family("unknown-width")
        with self.assertRaises(ValueError):
            jobs.heldout(group, (True, False), 16, True, False)

    def test_no_cross_job_state(self):
        group = jobs.family("independent-presentations")
        options = [jobs.heldout(group, (False, True), w, False, False) for w in jobs.WIDTHS]
        for a, b in zip(options, options[1:]):
            self.assertEqual(sum(r != s for r, s in zip(a["streams"], b["streams"], strict=True)), 2)
        options[0]["streams"][0]["amount"] = -1
        self.assertNotEqual(group["old"][0]["streams"][0]["amount"], -1)
        self.assertNotEqual(options[1]["streams"][0]["amount"], -1)
