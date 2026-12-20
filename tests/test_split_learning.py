from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from research.build_reuse import canonical, digest
from rigidity_benchmark.native_tools import SOURCE
from rigidity_benchmark.persistence_design import MENU
from rigidity_benchmark.runner import Reply
from rigidity_benchmark.split_forks import check_inputs
from rigidity_benchmark.split_learning import bind, enrollment, learn
from rigidity_benchmark.split_learning_control import CASES, assignments, audit, fixture
from rigidity_benchmark.split_menu_support import _compare
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import FINAL, LOOKUP, SKIP, request


class LearningTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plans = assignments()
        self.first = self.plans[0]
        self.record = learn(self.root / "old", self.first.lesson, fixture(CASES[0]))

    def stage(self, folder, plans, records, cache="warm"):
        return bind(self.root / folder, plans, enrollment(plans, cache=cache),
                    records, digest(canonical(records)), cache=cache)

    def test_denominators_and_no_export_of_private_inputs(self):
        result = audit(self.root / "example")
        self.assertEqual(result["counts"], dict(enrolled=8, old_attempted=16, fact_cards=16,
                         old_computed=14, old_operations=15, old_submitted=14, old_delivered=9,
                         with_delivery=6, with_note=6, writes=8, both_delivered_with_note=2,
                         eligible=4, staged_products=4, menus=28, worlds=112, decisions=39, attempts=39))
        self.assertEqual([r["owner"] for r in result["rows"] if r["staged"]], [1, 2, 3, 8])
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["scored_evaluations"], 0)
        for cache in ("warm", "cold"):
            for width in (2, 3, 4):
                row = result["menu_support"][f"{cache}-{width}"]
                self.assertEqual((row["stable"], row["changed"], row["wire_comparisons"]), (4, 12, 96))
                self.assertEqual(row["best_methods_distinct"], width if cache == "cold" else 1)
                self.assertEqual(row["best_methods_copies"], 1)
                self.assertEqual(row["strictly_better"], 0)
                self.assertEqual(row["old"], 12288 if cache == "cold" else 512)
                self.assertEqual(row["switch"], 12288)
                self.assertGreater(row["min_byte_delta"], 0)
        for key in ("events", "facts", "reply", "decisions_left", "workflow", "sha256", "saved_experience"):
            self.assertNotIn(key, json.dumps(result))

    def test_witness_beats_wrong_first_attempt_failed_last_episode_and_contradictory_writer(self):
        plans = [self.plans[2], self.plans[7]]
        records = [learn(self.root / f"old-{i}", p.lesson, fixture(CASES[p.lesson.owner-1]))
                   for i, p in enumerate(plans)]
        # Test the private archive after a JSON round trip.
        states, _ = self.stage("cold", plans, json.loads(canonical(records)), "cold")
        self.assertEqual(states[3].source_episode, 1)
        self.assertEqual(states[8].source_episode, 2)
        edits = [e["action"][1:] for e in records[0]["facts"][0]["events"] if e["status"] == "materialized"]
        self.assertEqual(len(edits), 2)
        for i, owner in enumerate((3, 8)):
            for panel in MENU:
                siblings, inputs = states[owner].inputs(panel)
                self.assertEqual(inputs["facts"], records[i]["facts"])
                self.assertEqual(inputs["note"], records[i]["note"])
                self.assertEqual(len({t.observation()["candidate_sha256"] for t in siblings.values()}), 1)
                self.assertTrue(all(t.workspace is None for t in siblings.values()))
                old = check_inputs(siblings, **inputs)
                self.assertEqual(old, plans[i].lesson.orders)
                if owner == 3:
                    self.assertEqual(old, tuple(edits[-1]))
                    self.assertNotEqual(old, tuple(edits[0]))
                else:
                    self.assertNotEqual(old, tuple(inputs["note"].split()))
                self.assertNotIn(inputs["note"], repr(states[owner]))

    def test_sibling_copies_receive_identical_facts_and_only_one_note(self):
        states, _ = self.stage("warm", [self.first], [self.record])
        history = states[1]
        siblings, inputs = history.inputs(MENU[0])
        t = next(iter(siblings.values()))
        q = request(t, "lookup", SOURCE, LOOKUP, **inputs)
        without = deepcopy(q.content)
        self.assertEqual(without.pop("saved_experience"), self.record["note"])
        self.assertEqual(replace(q, content=without).wire_bytes(),
                         request(t, "bare", SOURCE, LOOKUP, facts=self.record["facts"]).wire_bytes())
        self.assertNotIn("target_sha256", json.dumps(q.content))
        inputs["facts"].clear()
        t.apply([["publish"]])
        clean, unedited = history.inputs(MENU[0])
        self.assertEqual(len(unedited["facts"]), 2)
        self.assertTrue(all(t.actions_used == 3 for t in clean.values()))

    def test_normalizing_offered_methods_never_hides_a_history_or_budget_change(self):
        states, _ = self.stage("menu", [self.first], [self.record])
        copies, inputs = states[1].inputs(("copies", 2))
        diverse, _ = states[1].inputs(("distinct", 2))
        a, b = copies[PAIRS[0]], diverse[PAIRS[0]]
        self.assertEqual(len(_compare(a, b, LOOKUP, inputs)), 2)
        b.trail[0]["status"] = "drift"
        with self.assertRaises(ValueError):
            _compare(a, b, LOOKUP, inputs)
        b = states[1].inputs(("distinct", 2))[0][PAIRS[0]]
        b.actions_used += 1
        with self.assertRaises(ValueError):
            _compare(a, b, FINAL, inputs)

    def test_hidden_rule_cannot_reach_uninspected_old_decisions(self):
        first_wires = set()
        for index, pair in enumerate(PAIRS):
            seen = []

            def respond(req):
                self.assertNotIn("target_sha256", json.dumps(req.content))
                if not req.memory and not req.content["historical_facts"]:
                    seen.append(req.wire_bytes())
                    self.assertIsNone(req.content["current_catalog"])
                    if req.content["operation"] == LOOKUP:
                        return Reply(SOURCE, "completed", json.dumps(dict(tool=SKIP)),
                                     (dict(status="fixture", usage={}),))
                    self.assertEqual(req.content["operation"], FINAL)
                    return Reply(SOURCE, "blocked", None, (dict(status="fixture", usage={}),))
                if req.memory:
                    self.assertEqual(len(req.content["historical_episodes"]), 2)
                else:
                    self.assertEqual(len(req.content["historical_facts"]), 1)
                return fixture(CASES[0])(req)

            learn(self.root / f"hidden-{index}", replace(self.first.lesson, orders=pair), respond)
            self.assertEqual(len(seen), 2)
            first_wires.add(tuple(seen))
        self.assertEqual(len(first_wires), 1)

    def test_change_to_future_data_does_not_rewrite_old_inputs(self):
        other = replace(self.first, heldout=222501, menu_seed=222502)
        other_record = learn(self.root / "elsewhere", other.lesson, fixture(CASES[0]))
        self.assertEqual(canonical(other_record), canonical(self.record))
        self.assertNotEqual(enrollment([other], cache="warm"), enrollment([self.first], cache="warm"))

    def test_owner_missing_slot_foreign_receipt_fact_note_and_extra_charge(self):
        for i in range(9):
            h = deepcopy(self.record)
            d = h["decisions"]
            if i == 0:
                h["owner"] += 1
            elif i == 1:
                d.pop(1)
            elif i == 2:
                d[0]["slot"] = "different"
            elif i == 3:
                d[-1]["request_sha256"] = "drift"
            elif i == 4:
                h["facts"][0]["outcome"] = "rejected"
            elif i == 5:
                h["note"] += " changed"
            elif i == 6:
                d[0]["reply"]["attempts"] = []
            elif i == 7:
                d.append(deepcopy(d[-1]))
            else:
                h["usage"][SOURCE]["physical_requests"] += 1
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.stage(f"bad-{i}", [self.first], [h])
            self.assertFalse((self.root / f"bad-{i}" / "heldout").exists())

    def test_no_substitutions_or_dropping_failed_histories(self):
        plans = self.plans[:2]
        registration = enrollment(plans, cache="warm")
        h = learn(self.root / "bad-lesson", plans[1].lesson, fixture(CASES[3]))
        cohort = [self.record, h]
        seal = digest(canonical(cohort))
        for p, rows, cache in ((plans, cohort[::-1], "warm"), (plans[:1], cohort[:1], "warm"),
                               (plans, cohort, "cold"), (plans, cohort[:1], "warm")):
            with self.assertRaises(ValueError):
                bind(self.root / "invalid", p, registration, rows, seal, cache=cache)
        # An edited note and its edited answer may agree with each other, but not the external seal.
        cohort[-1]["note"] = "changed"
        cohort[-1]["decisions"][-1]["reply"]["text"] = json.dumps(dict(workflow="changed"))
        with self.assertRaises(ValueError):
            bind(self.root / "invalid", plans, registration, cohort, seal, cache="warm")
        self.assertFalse((self.root / "invalid").exists())

    def test_detect_reused_data_inside_and_across_histories(self):
        other = self.plans[1]
        for dup in (self.first, replace(other, heldout=self.first.lesson.seeds[1]),
                    replace(other, heldout=other.lesson.seeds[0]),
                    replace(other, lesson=replace(other.lesson, seeds=self.first.lesson.seeds))):
            with self.assertRaises(ValueError):
                enrollment([self.first, dup], cache="warm")
        # Distinct seeds or renamed paths are insufficient if physical content repeats.
        with patch("rigidity_benchmark.split_learning._inputs", return_value=("same", "pair")):
            h = learn(self.root / "duplicate", self.first.lesson, fixture(CASES[0]))
            with self.assertRaisesRegex(ValueError, "physical input"):
                self.stage("collision", [self.first], [h])

    def test_unknown_transport_stops_and_missing_usage_survives_replay_once(self):
        def waiting(req):
            return replace(fixture(CASES[0])(req), status="unresolved")

        with self.assertRaisesRegex(ValueError, "Unknown response"):
            learn(self.root / "pending", self.first.lesson, waiting)

        def retried(req):
            normal = fixture(CASES[0])(req)
            if req.memory:
                return replace(normal, attempts=(dict(status="429", usage={}), *normal.attempts))
            return normal

        h = learn(self.root / "retry", self.first.lesson, retried)
        self.assertEqual(h["usage"][SOURCE]["unknown"]["input_tokens"], 6)
        _, summary = self.stage("replayed", [self.first], [h])
        self.assertEqual(summary["counts"]["decisions"], 5)
        self.assertEqual(summary["counts"]["attempts"], 6)
