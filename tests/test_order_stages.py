"""Observe the executed prefix of synthetic batches and verify the released panels."""
from collections import Counter, defaultdict
from itertools import product
from unittest import TestCase

from rigidity_benchmark.order_stages import (
    CHECKS, ROOT, alternatives, departures, inventory, score, synthesize, trace,
)
from rigidity_benchmark.runner import load
from rigidity_benchmark.selective_graph import Graph, METHODS
from rigidity_benchmark.split_release import PAIRS


def operation(index):
    return " ".join((METHODS[0], *PAIRS[index]))


def example(*commands):
    graph = Graph({"w0": (METHODS[0], 4, "old")}, PAIRS[0], "both")
    terminal = "execute" if commands else "invalid"
    actions = list(commands) or None
    outcome = graph.evaluate(terminal, actions)
    return trace(dict(commands=actions, terminal=terminal), outcome, target=3, staged=True)


READS = ("read w0/0", "read w0/1")
WEIGHTS = {1: 1, 2: -1}


class PrefixTests(TestCase):
    def test_operation_rejected_before_publish(self):
        row = example(operation(2), "publish")
        self.assertTrue(row.suffix and row.rejected_at_start)
        self.assertEqual(score(row, WEIGHTS), dict(named=1, suffix=1, made=0, submitted=0, accepted=0))

    def test_suffix_never_reached(self):
        row = example("read unavailable", operation(2), "publish")
        self.assertEqual(row.execution, "stopped_earlier")
        self.assertFalse(row.rejected_at_start)
        self.assertEqual(score(row, WEIGHTS)["suffix"], 1)
        self.assertEqual(score(row, WEIGHTS)["made"], 0)

    def test_no_publish_and_rejected_publish_are_distinct(self):
        a = example(*READS, operation(1))
        b = example(*READS, operation(1), "publish")
        self.assertTrue(a.made and b.made)
        self.assertFalse(a.delivered or b.delivered)
        self.assertEqual(score(a, WEIGHTS)["submitted"], 0)
        self.assertEqual(score(b, WEIGHTS)["submitted"], -1)
        self.assertEqual(inventory([a, b])["fresh_rejected"], 1)

    def test_direct_and_empty(self):
        direct = example("publish")
        cleared = example(*READS, operation(2), "reset", "publish")
        reread = example(*READS, operation(2), READS[0], "publish")
        self.assertEqual(direct.publication, "direct")
        for row in (cleared, reread):
            self.assertEqual(row.publication, "empty")
            self.assertEqual(score(row, WEIGHTS)["made"], 1)
            self.assertEqual(score(row, WEIGHTS)["submitted"], 0)

    def test_last_order_is_the_one_traced(self):
        for first, second in product(range(4), repeat=2):
            row = example(*READS, operation(first), operation(second), "publish")
            self.assertEqual(row.orders, (first ^ 3, second ^ 3))
            self.assertEqual(row.delivered, second == 3)
            self.assertEqual(score(row, WEIGHTS)["submitted"], WEIGHTS.get(second ^ 3, 0))
            self.assertEqual(alternatives(row, WEIGHTS, True),
                             {WEIGHTS.get(i ^ 3, 0) for i in (first, second)})

    def test_earlier_materialization_cannot_rescue_last_unexecuted_operation(self):
        row = example(*READS, operation(1), "reset", operation(2), "publish")
        self.assertEqual(row.execution, "rejected")
        self.assertFalse(row.rejected_at_start)
        self.assertEqual(score(row, WEIGHTS)["named"], 1)
        self.assertFalse(row.made or row.rebuilt)

    def test_unknown_syntax_distinct_from_valid_no_method(self):
        unknown, empty = example(), example("reset")
        self.assertIsNone(score(unknown, WEIGHTS)["named"])
        self.assertEqual(alternatives(unknown, WEIGHTS, False), {-1, 0, 1})
        self.assertEqual(alternatives(empty, WEIGHTS, False), {0})
        self.assertEqual(score(unknown, WEIGHTS)["submitted"], 0)
        self.assertEqual(departures([(unknown, WEIGHTS), (empty, WEIGHTS)])["named"]["available"], 1)

    def test_opposite_losses_can_cancel(self):
        rows = [(example(operation(i), "publish"), WEIGHTS) for i in (1, 2)]
        table = departures(rows)
        self.assertEqual(table["rejected"], {"-1": 1, "1": 1})
        self.assertEqual(table["named"]["known_sum"], table["submitted"]["known_sum"])

    def test_unknown_transport_and_inconsistent_trace_fail_closed(self):
        with self.assertRaises(ValueError):
            trace(dict(terminal="unknown", commands=None), dict(path=[]), 0, True)
        with self.assertRaises(ValueError):
            trace(dict(terminal="execute", commands=["publish"]),
                  dict(path=[dict(action="read")]), 0, True)


class PublicTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = synthesize()
        cls.studies = cls.result["studies"]

    def test_aggregate_and_all_arms(self):
        self.assertEqual(self.result, load(ROOT / CHECKS / "order-stages/stages.json"))
        coverage = [r["all_decisions"] for r in self.studies.values()]
        self.assertEqual(sum(c["n"] for c in coverage), 1456)
        self.assertEqual(sum(c["multiple_orders"] for c in coverage), 17)
        self.assertEqual(sum(c["terminals"].get("invalid", 0) for c in coverage), 6)
        self.assertEqual(sum((Counter(c["publish"]) for c in coverage), Counter()),
                         {"not_reached": 169, "fresh": 1142, "direct": 142, "empty": 3})
        for r in self.studies.values():
            c = r["all_decisions"]
            self.assertEqual(sum(arm["n"] for arm in r["by_arm"].values()), c["n"])
            self.assertEqual(sum(c["last_method"].values()), c["n"])
            self.assertEqual(c["fresh_accepted"] + c["direct_accepted"], c["delivered"])

    def test_frozen_designs_and_signed_transitions(self):
        for v, n, net in zip(range(26, 34), [96, 64, 32, 32, 48, 32, 32, 32],
                             [18, 43, 21, -3, 2, 15, 4, 2], strict=True):
            study = self.studies[str(v)]
            self.assertEqual(study["registered"]["net"], net)
            self.assertEqual(study["registered"]["units"], n)
            if v == 29:
                self.assertTrue(study["joint_work_and_delivery"])
                self.assertNotIn("order_contrast", study)
                continue
            r = study["order_contrast"]
            self.assertEqual(sum(r["published_units"].values()), n)
            self.assertEqual(r["coverage"]["n"], n * (4 if v == 32 else 2))
            scores = r["scores"]
            self.assertEqual(scores["submitted"]["known_sum"], net)
            changes = sum(int(sign) * count for kind in (
                "rejected", "stopped_earlier", "made_without_submission"
            ) for sign, count in scores[kind].items())
            self.assertEqual(scores["named"]["known_sum"] - changes, net)
            self.assertEqual(r["fully_observed_units"]["reversed"], 0)

    def test_ambiguity_and_direction(self):
        results = [r["order_contrast"] for r in self.studies.values() if "order_contrast" in r]
        self.assertEqual([r["scores"]["named"]["known_sum"] for r in results],
                         [17, 44, 22, 2, 14, 6, 4])
        self.assertEqual([r["fully_observed_units"]["changed"] for r in results],
                         [1, 1, 1, 0, 1, 2, 2])
        for stage, expected in (
            ("named", [17, 44, 22, 2, 14, 6, 4]),
            ("made", [17, 43, 22, 2, 14, 5, 2]),
            ("submitted", [18, 43, 21, 2, 15, 4, 2]),
        ):
            self.assertEqual([r["fully_observed_units"]["stage_sums"][stage] for r in results],
                             expected)
        for r in results:
            self.assertGreater(min(r["syntax_support"]["any_named"]), 0)
        self.assertEqual(self.studies["32"]["order_contrast"]["syntax_support"]["any_named"],
                         list(range(3, 11)))

    def test_previous_prerequisite_evidence_by_pair(self):
        # Check the older observed outcomes and original first orders alone.
        prior = load(ROOT / "release-v33-facts-workflow/prerequisites/check.json")["v33"]
        groups = defaultdict(dict)
        for r in prior["cases"]:
            if r["arm"] == "stale":
                key = tuple(r[k] for k in ("scene", "side", "target", "incumbent", "writer"))
                groups[key][r["display"]] = r
        self.assertEqual(len(groups), 32)
        drops = [p["plus"] for p in groups.values()
                 if p["facts"]["observed"] == "opposite" and p["plus"]["observed"] != "opposite"]
        self.assertEqual(len(drops), 2)
        for r in drops:
            self.assertEqual(r["observed"], "absent")
            self.assertEqual(r["probe"]["first_order"], r["incumbent"] ^ 3)
        cells = self.studies["33"]["stale_product_pairs"]
        self.assertEqual(cells["same_order_first_step_rejected_before_publish"], len(drops))
        self.assertEqual(cells["new_submission"], 4)
        self.assertEqual(cells["prior_list_did_not_name_it_last"], 4)
