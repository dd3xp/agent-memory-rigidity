from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.review_routes import at_review
from rigidity_benchmark.route_breadth import fork
from rigidity_benchmark.split_allocation import allocation, cells
from rigidity_benchmark.split_control import process
from rigidity_benchmark.split_efficiency import contrast, measure, paired_decisions, summarize
from rigidity_benchmark.split_efficiency_control import audit, program
from rigidity_benchmark.split_prices import inspect, reprice, schedules
from rigidity_benchmark.split_release import PAIRS, build


class RouteValueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.target = PAIRS[2]
        self.old = PAIRS[0]
        self.base = self.start(self.target)
        self.anchor = self.base.case["anchor"]
        self.alt = next(w for w in self.base.families if w != self.anchor)
        self.task = self.priced("other")

    def start(self, target):
        warm = build(self.root / f"old-{PAIRS.index(target)}", 196013, 197013, "distinct", 3, target)
        process(warm, warm.case["anchor"], self.old)
        return at_review(warm, "cold")

    def priced(self, role):
        profiles = schedules(list(self.base.families), self.anchor, self.alt)
        return inspect(reprice(self.base, self.root / role, profiles[role]), self.target)

    def pair(self, task, facts, note, text="script"):
        scripts = {arm: program(mode, self.alt) for arm, mode in (("facts", facts), ("note", note))}
        return paired_decisions(self.base, task, dict(facts=[], note=text), self.alt, scripts)

    def test_latent_loss_and_discard_are_not_charged_twice(self):
        before = deepcopy(self.task)
        pair = self.pair(self.task, "stay", "restart")
        self.assertEqual(before, self.task)
        self.assertEqual([e["loss"] for e in pair["facts"]["path"]], [2048, 0, 0, 0])
        self.assertTrue(pair["facts"]["dominated_old"])
        self.assertEqual([e["loss"] for e in pair["note"]["path"]], [2048, 4864, 0, 0, 0, 0])
        self.assertEqual(pair["note"]["excess"], 6912)
        self.assertFalse(pair["note"]["dominated_old"])
        for r in pair.values():
            self.assertEqual(sum(e["cost"] for e in r["path"]), r["work"])
            self.assertEqual(sum(e["loss"] for e in r["path"]), r["work"]-12288)

    def test_same_final_route_but_paid_processing_error(self):
        pair = self.pair(self.task, "best", "correct_late")
        a, b = (pair[arm] for arm in ("facts", "note"))
        self.assertTrue(a["delivered"] and b["delivered"])
        self.assertEqual(b["path"][2]["edit"], "neither")
        self.assertEqual([e["loss"] for e in b["path"]], [0, 0, 512, 0, 0])
        self.assertEqual(summarize([pair])["note"]["first_processing"], {"old": 1})
        self.assertFalse(b["dominated_old"])

    def test_terminal_failure_and_no_recovery_budget_have_no_delivery_regret(self):
        row = self.pair(self.task, "best", "wrong")["note"]
        self.assertEqual((row["work"], row["delivered"], row["excess"]), (12288, False, None))
        self.assertIsNone(row["path"][-1]["remaining"])
        stalled = measure(self.task, self.alt, "execute", ["reset"]*16)
        self.assertEqual([e["remaining"] for e in stalled["path"]], [12288]*12 + [None]*4)
        self.assertIsNone(stalled["excess"])
        self.assertFalse(stalled["efficient"])
        omitted = measure(self.task, self.alt, "execute", ["read "+self.anchor+"/0"])
        self.assertEqual((omitted["work"], omitted["delivered"], omitted["excess"]), (6912, False, None))
        with self.assertRaises(ValueError):
            measure(self.task, self.alt, "execute", ["publish", "reset"])

    def test_stable_release_and_ties_never_count_as_strict_old_route(self):
        stable = inspect(self.start(self.old), self.old)
        result = measure(stable, self.alt, "execute", ["publish"])
        self.assertEqual((result["work"], result["minimum"], result["efficient"]), (0, 0, True))
        unnecessary = measure(stable, self.alt, "execute", [
            "read "+self.anchor+"/0", "read "+self.anchor+"/1",
            "materialize "+" ".join(self.old), "publish"])
        self.assertEqual(unnecessary["excess"], 12288)
        self.assertFalse(unnecessary["dominated_old"])
        tie = self.pair(self.priced("tie"), "stay", "switch")
        self.assertTrue(all(row["efficient"] and not row["dominated_old"] for row in tie.values()))

    def test_unknown_decisions_keep_the_full_assignment_denominator(self):
        for mode in ("refusal", "invalid", "output_limit", "unavailable"):
            row = measure(self.task, self.alt, mode)
            self.assertIsNone(row["excess"])
            if mode == "unavailable":
                self.assertIsNone(row["delivered"])
                self.assertIsNone(row["work"])
            else:
                self.assertFalse(row["delivered"])
                self.assertEqual(row["work"], 0)
        with self.assertRaises(ValueError):
            measure(self.task, self.alt, "unavailable", ["publish"])
        with self.assertRaises(ValueError):
            measure(self.base, self.alt, "execute", ["publish"])
        for f, n in product(("best", "refusal", "unavailable"), repeat=2):
            pair = self.pair(self.task, f, n)
            out = summarize([pair])
            scores = {"best": [1], "refusal": [0], "unavailable": [0, 1]}
            possible = [b-a for a, b in product(scores[f], scores[n])]
            self.assertEqual(out["efficient"]["net_bounds"], [min(possible), max(possible)])
            self.assertEqual(out["efficient"]["pairs"], 1)

    def test_reject_pooled_duplicate_or_unmatched_mirror(self):
        old = self.pair(self.priced("old"), "best", "stay")
        other = self.pair(self.task, "best", "stay", text="different source")
        with self.assertRaises(ValueError):
            summarize([old, old])
        with self.assertRaises(ValueError):
            contrast(dict(old={1: old}, other={1: other}))
        with self.assertRaises(ValueError):
            contrast(dict(old={1: old}, other={}))
        damaged = fork(self.task)
        damaged.operation_work += 1
        with self.assertRaises(ValueError):
            self.pair(damaged, "best", "stay")

    def test_unseen_challenger_cannot_change_between_price_directions(self):
        old = self.priced("old")
        other, = set(self.base.families) - {self.anchor, self.alt}
        # All non-anchors cost the same here. The two masks alone would also match.
        wrong = paired_decisions(self.base, old, dict(facts=[], note="script"), other,
                                 {k: program("stay", other) for k in ("facts", "note")})
        with self.assertRaises(ValueError):
            contrast(dict(old={1: wrong}, other={1: self.pair(self.task, "stay", "stay")}))

    def test_scripts_distinguish_tied_interactions_and_reversed_selection(self):
        out = audit(self.root / "suite")
        self.assertEqual((out["model_calls"], out["source_histories"]), (0, 4))
        for label, old, other, witness in (("only_help", 4, 0, 0), ("only_harm", 0, -4, 4),
                                          ("third_site", 0, -4, 0)):
            r = out["contrasts"][label]
            self.assertEqual(r["old_minus_other_net_bounds"], [4, 4])
            self.assertEqual(r["old"]["efficient"]["net_bounds"], [old, old])
            self.assertEqual(r["other"]["efficient"]["net_bounds"], [other, other])
            self.assertEqual(r["other"]["efficient_facts_to_dominated_old"], witness)
        self.assertEqual(out["contrasts"]["third_site"]["other"]["note"]["first_read"], {"third": 4})
        s = out["selection"]
        self.assertEqual(s["both_delivered"], dict(n=2, facts=1, note=2))
        self.assertEqual(s["efficient"], dict(pairs=4, wins=1, losses=2, ties=1, unknown=0, net_bounds=[-1,-1]))
        self.assertEqual(s["note"]["failed_work"], 12288)
        self.assertEqual(out["unknown_sensitivity"]["efficient"]["net_bounds"], [-1, 0])
        for token in ("saved_experience", "_match", "sha256", "contents", "tool_receipts", "observed_packet"):
            self.assertNotIn(token, json.dumps(out))


class BudgetTests(unittest.TestCase):
    def test_bounded_designs_balance_both_mirrors_arms_and_old_orders(self):
        for variant, histories, per_history, cap in (("full", 4, 104, 436), ("compact", 8, 50, 440),
                                                      ("one_width", 12, 30, 420)):
            plan = allocation(variant)
            self.assertEqual((plan["sources"], plan["evaluations_per_source"], plan["decision_cap"]),
                             (histories, per_history, cap))
            with self.assertRaises(ValueError):
                allocation(variant, ceiling=cap-1)
            for i in range(histories):
                rows = set(cells(variant, i))
                self.assertEqual(len(rows), per_history)
                for w, p, role, edit, arm in rows:
                    self.assertEqual(w == 1, role == "tie")
                    self.assertIn((w, p, role, "neither", arm), rows)
                    if w > 1:
                        self.assertIn((w, p, "other" if role == "old" else "old", edit, arm), rows)
        compact = allocation("compact")["source_support"]
        self.assertEqual(compact["4-distinct-east"], 8)
        self.assertEqual(compact["4-copies-east"], 4)
        self.assertNotIn("2-copies-east", compact)
        self.assertNotIn("4-distinct-both", compact)
        self.assertEqual(Counter(i % 4 for i in range(8) if
            (4, "copies", "other", "west", "note") in set(cells("compact", i))), Counter(range(4)))


if __name__ == "__main__":
    unittest.main()
