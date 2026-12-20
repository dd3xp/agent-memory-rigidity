from collections import Counter
import unittest

from rigidity_benchmark.crossed_history_control import EDGES, outcome_controls, presentations, qualify
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS


class CrossedHistoryControls(unittest.TestCase):
    def test_even_matching(self):
        self.assertEqual(Counter(x for e in EDGES for x in e), Counter({i: 2 for i in range(4)}))
        self.assertEqual(Counter(edit_mask(PAIRS[a], PAIRS[b]) for a, b in EDGES), {"east": 2, "west": 2})

    def test_unique_empty_arm_and_independent_owners(self):
        left, right = [dict(facts=[i], note=str(i)) for i in (1, 2)]
        views = list(presentations(left, right))
        self.assertEqual(len(views), 7)
        self.assertEqual([name for name, f, n in views if not f and not n], ["none"])
        self.assertEqual([(f, n) for name, f, n in views if f and n], [([1], "1"), ([2], "2")])

    def test_scripted_reversals(self):
        data = qualify()
        self.assertEqual(data["model_calls"], 0)
        self.assertEqual(data["totals"]["heldout_slots"], 224)
        self.assertEqual(data["totals"]["checked_order_variants"], 1024)
        self.assertEqual(data["totals"]["no_history_slots"], 32)
        checks = data["outcome_controls"]
        self.assertEqual(checks["ignoring_source"], 625)
        self.assertEqual(checks["constants"], [[0, 8]]*4)
        self.assertEqual(checks["copy_source"], [32, 32])
        self.assertEqual(checks["follow_catalog"], [0, 0])
        self.assertEqual(checks["no_product"], [0, 0])
        scenes = data["scenes"]
        self.assertEqual(list(Counter(r["immutable_scene_sha256"] for r in scenes).values()), [2]*16)
        self.assertEqual(Counter(r["switch"] for r in scenes), {"east": 16, "west": 16})

    def test_bad_mirror(self):
        with self.assertRaises(ValueError):
            outcome_controls([dict(matched_order=0, stale_order=0)])
