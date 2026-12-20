"""Bounded, synthetic note features. No archived text in these tests."""
import json
from unittest import TestCase

from rigidity_benchmark.history_order_audit import comparisons, indicators, tally
from rigidity_benchmark.split_release import PAIRS


class OriginAudit(TestCase):
    def test_multiple_mentions_are_not_a_unique_instruction(self):
        text = "advance "+"|".join(PAIRS[1])+"\n"+" ".join(PAIRS[2])
        r = indicators(text, 1)
        self.assertTrue(r["adjacent"] and r["method_adjacent"] and r["competing_pair"])
        self.assertTrue(indicators(text, 2)["adjacent"])
        self.assertFalse(indicators(text, 2)["method_adjacent"])

    def test_missing_pair_or_intervening_text(self):
        first, second = PAIRS[1]
        text = first+" separate "+second
        self.assertTrue(indicators(text, 1)["sufficient_tokens"])
        self.assertFalse(indicators(text, 1)["adjacent"])
        self.assertFalse(indicators(first, 0)["sufficient_tokens"])
        self.assertFalse(indicators(first+"_suffix "+second, 1)["sufficient_tokens"])
        self.assertTrue(indicators(first.upper()+", "+second, 1)["adjacent"])
        with self.assertRaises(ValueError):
            indicators(None, 1)

    def test_direct_reuse_and_equivalence(self):
        plan = dict(study="release-v29-selective-reuse",
                    acquisition=[dict(lesson=dict(owner=1, orders=PAIRS[0]))])
        acts = dict(enrolled=[dict(owner=1, staged=True)])
        def row(arm, route, target, free, submitted, delivered):
            return dict(kind="example", owner="1", width="1", source="0", arm=arm, target=str(target),
                        free=str(free), submitted=str(submitted), delivered=str(delivered), route=route)
        for goal, ok in [(1, True), (2, False)]:
            for route in ("direct", "rebuilt_old"):
                rows = [row("facts", "rebuilt_current", goal, 1, goal, True),
                        row("note", route, goal, 1, 0, ok)]
                _, _, pairs = comparisons(plan, acts, rows)
                result = tally(pairs, {1: indicators("unpublished-test-marker", 0)})["example"]
                self.assertEqual(result["losses"], int(not ok))
                self.assertEqual(result["loss_rebuilt_origin_without_adjacent"],
                                 int(not ok and route != "direct"))
                self.assertNotIn("unpublished", json.dumps(result))
                with self.assertRaises(ValueError):
                    comparisons(plan, acts, rows[1:])
                with self.assertRaises(ValueError):
                    comparisons(plan, acts, rows+rows)

    def test_do_not_combine_two_displays(self):
        plan = dict(study="release-v31-receipt-visibility",
                    acquisition=[dict(lesson=dict(owner=i+1, orders=PAIRS[i])) for i in range(2)])
        acts = dict(enrolled=[dict(owner=i+1, staged=True) for i in range(2)])
        rows = [dict(scene="0", direction="0", arm=a, writer=str(i), submitted="0", delivered="True",
                     target="0", display=d) for d in ("shown", "withheld")
                for i, a in enumerate(("off", "current", "stale"))]
        _, _, pairs = comparisons(plan, acts, rows)
        self.assertEqual(len(tally(pairs)), 4)
        rows[0]["delivered"] = "False"
        with self.assertRaises(ValueError):
            comparisons(plan, acts, rows)

    def test_competing_origin_is_not_the_most_recent_error(self):
        plan = dict(study="release-v32-competing-visibility",
                    acquisition=[dict(lesson=dict(owner=i+1, orders=PAIRS[i])) for i in range(2)])
        acts = dict(enrolled=[dict(owner=i+1, staged=True) for i in range(2)])
        rows = [dict(scene="0", direction="0", arm=a, writer=str(i), submitted=order,
                     delivered=str(order == "0"), target="0", display="shown", incumbent="2", route=route)
                for i, (a, order, route) in enumerate((("off", "0", "target"),
                                                      ("current", "0", "target"),
                                                      ("stale", "2", "repeat")))]
        pairs = comparisons(plan, acts, rows)[-1]
        failure = tally(pairs)["stale_shown"]
        self.assertEqual(failure["losses"], 1)
        self.assertEqual(failure["loss_rebuilt_origin"], 0)
        rows[-1].update(submitted="1", route="opposite")
        matched = tally(comparisons(plan, acts, rows)[-1])["stale_shown"]
        self.assertEqual(matched["loss_rebuilt_origin"], 1)
