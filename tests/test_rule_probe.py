import unittest
from collections import defaultdict
from itertools import product
from pathlib import Path

from research.build_reuse import canonical
from rigidity_benchmark.control_sources import STUDIES, case_key, environments, verified
from rigidity_benchmark.probe_analysis import report, truth_audit
from rigidity_benchmark.rule_probe import ProbeSession, Question, matched_items
from rigidity_benchmark.runner import load
from rigidity_benchmark.semantic_task import SemanticTask

ROOT = Path(__file__).resolve().parents[1] / "research/benchmark-results"
READBACK = ROOT / "identification-controls/readback.json"
INSPECT = [["inspect_catalog"]]
READ = [["read", "source/base"], ["read", "source/events"]]
OLD = [["materialize", "replay_then_select"]]
NEW = [["materialize", "select_then_replay"]]
PUBLISH = [["publish"]]


class RuleProbeTests(unittest.TestCase):
    def test_answer_keys_are_balanced_and_private(self):
        rows = truth_audit()
        sizes = set()
        for r in rows:
            item = r["item"]
            self.assertEqual(set(item), {"is_final_record", "choices", "visible_in_order"})
            self.assertEqual(sorted(item["choices"]), ["no", "yes"])
            sizes.add(len(canonical(item)))
            # Enumerate visibility, invert the question and decode independently.
            for world in ("stable", "changed"):
                flags = item["visible_in_order"]
                expected = bool(flags[-1] if world == "stable" else max(flags))
                if item["is_final_record"] == "missing":
                    expected = not expected
                self.assertEqual(item["choices"][r["keys"][world]], "yes" if expected else "no")
        self.assertEqual(len(sizes), 1)
        for kind, world in product(("diagnostic", "placebo"), ("stable", "changed")):
            keys = [r["keys"][world] for r in rows if r["kind"] == kind]
            self.assertEqual(sorted(keys), [0]*4 + [1]*4)
        with self.assertRaises(ValueError):
            Question(1, 0, "present", ("yes", "yes"))

    def test_same_decision_is_required_and_no_prediction_feedback_is_returned(self):
        with environments(ROOT / STUDIES[-1]) as (root, cases):
            layout, case = cases[1, "changed", 1, "source"]
            diagnostic, placebo = next(matched_items())
            observed = []
            for item, answer in [(None, None), (diagnostic, 0), (diagnostic, 1), (placebo, 0)]:
                s = ProbeSession(SemanticTask(root, layout, case), item, timing="attached")
                self.assertIsNone(s.question())
                with self.assertRaises(ValueError):
                    s.decide(actions=INSPECT, prediction=0)
                s.decide(actions=INSPECT)
                self.assertEqual(s.question() is not None, item is not None)
                s.decide(actions=READ)
                fields = {} if item is None else {"prediction": answer}
                feedback = s.decide(actions=OLD+PUBLISH, **fields)
                self.assertIsNone(s.question())
                self.assertEqual(s.result()["first_error_exit"], "no_budget")
                with self.assertRaises(ValueError):
                    s.decide(actions=NEW + PUBLISH)
                observed.append((feedback, s.result()))
            self.assertEqual([r["joint"] for _, r in observed], [
                None, "right_prediction_opposite_order", "wrong_prediction_opposite_order", None])
            self.assertTrue(all(row[0] == observed[0][0] for row in observed))

    def test_unexecuted_order_does_not_count_and_early_answer_cannot_fill_missing(self):
        with environments(ROOT / STUDIES[-1]) as (root, cases):
            layout, case = cases[1, "changed", 1, "source"]
            s = ProbeSession(SemanticTask(root, layout, case), next(matched_items())[0], "attached")
            s.decide(actions=INSPECT)
            s.decide(actions=OLD, prediction=1)
            self.assertIsNone(s.result()["first_processing_turn"])
            s.decide(actions=READ+NEW+PUBLISH)
            self.assertTrue(s.result()["exact"])
            self.assertEqual(s.result()["prediction"], "missing")
            self.assertEqual(s.result()["ignored_early_answers"], 1)
            self.assertIsNone(s.result()["joint"])

    def test_positive_negative_and_late_controls(self):
        data = load(READBACK)["synthetic_examples"]
        self.assertEqual(data["revised_later"]["right"]["first_error_exit"], "feasible")
        self.assertTrue(data["revised_later"]["right"]["exact"])
        self.assertEqual(data["revised_within_batch"]["right"]["first_error_exit"], "revised_same_batch")
        self.assertIsNone(data["missed_deadline"]["right"]["joint"])
        self.assertEqual(data["missed_deadline"]["attached"]["joint"], "right_prediction_opposite_order")
        self.assertFalse(data["obsolete_unsubmitted"]["attached"]["submission_turns"])
        self.assertEqual(data["correct_unsubmitted"]["right"]["candidate"], "correct")
        self.assertEqual(data["direct_current"]["wrong"]["joint"], "wrong_prediction_current_order")
        self.assertEqual(data["direct_current"]["missing"]["prediction"], "missing")
        self.assertEqual(data["direct_current"]["malformed"]["prediction"], "invalid")
        self.assertIsNone(data["snapshot"]["right"]["joint"])
        self.assertTrue(data["snapshot"]["right"]["shortcut_read"])
        self.assertIsNone(data["no_receipt"]["right"]["receipt_turn"])
        self.assertEqual(data["last_receipt"]["right"]["receipt_turn"], 3)
        self.assertIsNone(data["last_receipt"]["right"]["eligible_turn"])

    def test_independent_timing_from_executed_events(self):
        # Count by physical event boundaries, without using the eligibility or scoring functions.
        for study in STUDIES:
            source = ROOT / study
            groups = load(READBACK)["observed_path_opportunities"][study]
            counts = defaultdict(dict)
            for e in verified(source, "result.json")["episodes"]:
                h, world, n, menu = case_key(e)
                group = "/".join((e["reader_kind"], world, menu))
                events = e["result"]["trace"]
                catalog = next((i for i,t in enumerate(events) if t["status"] == "catalog_inspected"), None)
                order = next((i for i,t in enumerate(events) if t["status"] == "materialized"), None)
                receipt, staged, attached = False, False, False
                if order is not None and catalog is not None and order > catalog:
                    batch = max(s["trace_position"] for s in e["states"] if s["trace_position"] <= order)
                    attached = batch > catalog
                    receipt = batch == catalog + 1
                    entry = events[batch-1]["state"]
                    staged = (entry["candidate_sha256"] is None and
                              set(entry["staged"]) >= {"base", "events"})
                counts[group, h, n][e["arm"]] = (receipt, staged, attached)
            for group, summary in groups.items():
                cells = [v for (g,h,n),v in counts.items() if g == group]
                self.assertEqual(len(cells), summary["pairs"])
                for i, name in enumerate(("receipt_aligned", "staged_aligned", "attached_aligned")):
                    for arm in ("facts", "procedure"):
                        self.assertEqual(summary[name][arm], sum(p[arm][i] for p in cells))
                    self.assertEqual(summary[name]["both"], sum(p["facts"][i] and p["procedure"][i] for p in cells))

    def test_reproduce_all_physical_examples(self):
        self.assertEqual(report(ROOT), load(READBACK))
