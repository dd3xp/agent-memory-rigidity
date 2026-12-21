"""Falsification tests for directional workflow errors at a one-edit repair fork."""
from collections import Counter
from copy import deepcopy
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.mirror_background import background, submitted_product
from rigidity_benchmark.mirror_contrasts import exact, score
from rigidity_benchmark.mirror_correction import (
    ARMS, FIXTURE, Mirror, decision, difference, fingerprint, lessons, outcome,
    qualify, reversal, scenes, settings, stage,
)
from rigidity_benchmark.receipt_conflict_control import COST, OUTCOMES, files
from rigidity_benchmark.selective_graph import Graph, sign_distribution
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS

RESULTS = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"
CONTROL = RESULTS / "identification-controls" / "mirror-correction"


class MirrorDesignTest(TestCase):
    def test_both_single_edits_available_on_both_sides(self):
        roster = lessons(FIXTURE)
        self.assertEqual(len(roster), 8)
        self.assertEqual(len({k for h in roster for k in h.seeds}), 16)
        counts = Counter()
        for s in scenes():
            other = Mirror(s.panel, s.width, 1 - s.side)
            self.assertEqual(s.target ^ other.target, 3)
            self.assertEqual(s.incumbent, other.incumbent)
            self.assertEqual({s.incumbent ^ s.target, s.incumbent ^ other.target}, {1, 2})
            self.assertIsNone(s.author("off"))
            self.assertEqual(s.author("stale"), other.author("current"))
            self.assertEqual(roster[s.author("stale") - 1].orders, PAIRS[s.target ^ 3])
            counts[s.width, s.target, s.incumbent ^ s.target] += 1
        self.assertEqual(counts, Counter(product(range(1, 5), range(4), [1, 2])))

    def test_reject_bad_coordinates_and_arms(self):
        for coords in [(False, 1, 0), (4, 1, 0), (0, 0, 0), (0, 5, 0), (1, 2, True), (1, 2, 2)]:
            with self.assertRaises(ValueError):
                Mirror(*coords)
        with self.assertRaises(ValueError):
            Mirror(0, 1, 0).author("missing")

    def test_actual_file_index_and_graph_witnesses(self):
        counts = qualify()
        self.assertEqual(counts, json.loads((CONTROL / "control.json").read_bytes()))
        checked = counts["route_checks"]
        self.assertEqual(checked["both_wrong"], 32 * 8)
        self.assertEqual(checked["target"], 32 * 8)
        self.assertEqual(checked["overwrite_checks"], 32 * 6)
        self.assertEqual(checked["wrong_method"], 32 * 96)
        self.assertEqual(counts["unique_decision_inputs"], 32 * len(ARMS))

    def test_only_allowed_input_edits(self):
        with TemporaryDirectory() as tmp:
            scene = Mirror(2, 4, 0)
            base, _ = files(Path(tmp), scene, *settings(FIXTURE, scene.panel))
            task = stage(base, scene)
            plain = decision(task, "a", None)
            labeled = decision(task, "b", "Fixture")
            keys = fingerprint(plain, scene, None)
            self.assertEqual(fingerprint(labeled, scene, "Fixture")[1], keys[1])
            with self.assertRaises(ValueError):
                fingerprint(labeled, scene, None)
            with self.assertRaises(ValueError):
                fingerprint(labeled, Mirror(2, 4, 1), "Fixture")
            changed = deepcopy(labeled)
            changed.content["state"]["actions_left"] -= 1
            with self.assertRaises(ValueError):
                fingerprint(changed, scene, "Fixture")
            changed = deepcopy(labeled)
            changed.content["rules"]["final"] += " "
            self.assertNotEqual(fingerprint(changed, scene, "Fixture")[1], keys[1])

    def test_same_work_four_distinct_products(self):
        for s in scenes():
            orders = PAIRS[s.incumbent]
            graph = Graph({"w0": ("materialize", 5888, "old")}, orders, edit_mask(orders, PAIRS[s.target]))
            for target, tag in [(s.target, "target"), (s.incumbent, "repeat"),
                                (s.incumbent ^ 3, "opposite"), (s.target ^ 3, "both_wrong")]:
                action = " ".join(("materialize", *PAIRS[target]))
                result = graph.evaluate("execute", ["read w0/1", "read w0/0", action, "publish"])
                self.assertEqual(outcome(result, s), tag)
                self.assertEqual(result["work"], COST)
            self.assertEqual(outcome(graph.evaluate("execute", ["publish"]), s), "direct")
            for terminal in ("refusal", "invalid", "output_limit"):
                self.assertEqual(outcome(graph.evaluate(terminal, None), s), "absent")
            with self.assertRaises(ValueError):
                outcome({"terminal": "timeout"}, s)
            graph.distance.cache_clear()


class AttributionTest(TestCase):
    def test_product_shift_is_not_delivery_loss(self):
        for off, stale in product(OUTCOMES, repeat=2):
            delta = difference(off, stale)
            backward = difference(stale, off)
            self.assertEqual(delta["old_shift"], -backward["old_shift"])
            self.assertEqual(max(delta["old_shift"], 0),
                             delta["correct_to_old"] + delta["substituted"] + delta["new_wrong_submission"])
            self.assertEqual(delta["lost"], backward["rescued"])
            self.assertEqual(delta["correct_to_old"], backward["old_to_correct"])
            self.assertLessEqual(delta["correct_to_old"], delta["lost"])
        self.assertTrue(difference("repeat", "both_wrong")["substituted"])
        self.assertFalse(difference("repeat", "both_wrong")["lost"])
        with self.assertRaises(ValueError):
            difference("target", None)

    def test_strict_reversal_and_shared_no_note(self):
        for a, b in product(OUTCOMES, repeat=2):
            left = reversal(a, "target", b, "both_wrong")
            right = reversal(b, "target", a, "both_wrong")
            self.assertEqual(int(left["opportunity"]) + int(right["opportunity"]),
                             int((a == "target") != (b == "target")))
            self.assertEqual(left["reversal"], left["opportunity"])
            for bad in ("repeat", "direct", "opposite", "absent"):
                self.assertFalse(reversal(a, "target", b, bad)["reversal"])
        with self.assertRaises(ValueError):
            reversal(None, "target", "target", "both_wrong")

    def test_uncontested_shift_needs_six_for_the_exact_test(self):
        for hits in range(1, 7):
            self.assertEqual(sign_distribution(hits, 0, 32)["two_sided_p"], 2 ** (1 - hits))
        self.assertGreater(sign_distribution(5, 0, 32)["two_sided_p"], .05)
        self.assertLess(sign_distribution(6, 0, 32)["two_sided_p"], .05)

    def test_earlier_no_workflow_false_positives(self):
        result = background(RESULTS)
        self.assertEqual(result, json.loads((CONTROL / "background.json").read_bytes()))
        self.assertEqual([(r["both_wrong"], r["n"]) for r in result],
                         [(2, 48), (0, 32), (1, 32), (1, 32), (1, 32)])
        empty = dict(target="1", incumbent="0", submitted="", publication="True", terminal="execute")
        self.assertEqual(submitted_product(empty), "absent")
        with self.assertRaises(ValueError):
            submitted_product(dict(empty, submitted="2", terminal="invalid"))


class TrialScoringTest(TestCase):
    @staticmethod
    def fake(off, stale):
        return {s: dict(off=off, current="target", stale=stale) for s in scenes()}

    def test_every_eligible_scene_required_even_in_a_null_dataset(self):
        rows = self.fake("target", "target")
        self.assertEqual(score(range(4), rows)["primary"]["two_sided_p"], 1)
        sub = {s: row for s, row in rows.items() if s.panel == 3}
        self.assertEqual(score([3], sub)["primary"]["n"], 8)
        for eligible in ([], [1, 2], [3, 3], [True], [4]):
            with self.assertRaises(ValueError):
                score(eligible, sub)
        with self.assertRaises(ValueError):
            score([3], rows)
        sub[Mirror(3, 2, 0)]["current"] = None
        with self.assertRaises(ValueError):
            score([3], sub)

    def test_large_measured_shift_with_no_delivery_loss(self):
        trial = score(range(4), self.fake("repeat", "both_wrong"))
        self.assertTrue(trial["primary"]["positive"])
        self.assertEqual(trial["primary"]["substituted"], 32)
        self.assertEqual(trial["primary"]["lost"], 0)
        self.assertEqual(trial["opportunity"], 0)
        self.assertEqual(trial["reversal"], 0)

    def test_universal_loss_without_an_old_product(self):
        main = score(range(4), self.fake("target", "absent"))["primary"]
        self.assertFalse(main["positive"])
        self.assertEqual(main["lost"], 32)
        self.assertEqual(main["old_shift"], 0)
        self.assertEqual(main["ties"], 32)

    def test_shared_baseline_bounds_reversals(self):
        rows = self.fake("target", "both_wrong")
        for s, row in rows.items():
            if s.side == 0:
                row["off"] = "absent"
        trial = score(range(4), rows)
        self.assertEqual(trial["primary"]["correct_to_old"], 16)
        self.assertEqual(trial["primary"]["new_wrong_submission"], 16)
        self.assertEqual(trial["mirror_pairs"], 16)
        self.assertEqual(trial["opportunity"], 16)
        self.assertEqual(trial["reversal"], 16)
        self.assertEqual([r["n"] for r in trial["by_width"].values()], [8] * 4)
        self.assertEqual([r["reversal"] for r in trial["by_stale_writer"].values()], [4, 0] * 4)

    def test_exact_test_against_sign_convolution_for_every_possible_count(self):
        for plus in range(33):
            for minus in range(33 - plus):
                self.assertEqual(exact(plus, minus)["two_sided_p"],
                                 sign_distribution(plus, minus, 32)["two_sided_p"])
        for plus, minus in ((-1, 0), (True, 0), (0, 33)):
            with self.assertRaises(ValueError):
                exact(plus, minus)
