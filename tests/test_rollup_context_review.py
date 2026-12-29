"""Anonymous episode-context review on generated actions only."""
from copy import deepcopy
import json
from random import Random
from unittest import TestCase

from research.rollup_context_public import decode, encode
from research.rollup_context_review import anonymous_counts, review
from tests.test_rollup_context_pairs import make, evaluate


def records(panels):
    return [dict(owner=i+1, cell=[p, l], arm=a, result=r)
            for i, row in panels.items() for (p, a, l), r in row.items()]


def synthetic(panels):
    return anonymous_counts(records(panels), evaluate(panels))


def identical_visible_totals(first):
    # Symbols: procedure before and near, then demonstration before and near.
    # The first three types occur five times. The final 17 histories coincide.
    mixed = ["0101", "1110", "1000"] if first else ["0100", "1101", "1010"]
    codes = mixed*5 + ["1000"]*15 + ["0000"]*2

    def policy(i, p, a, t):
        if p == "stable":
            return "old"
        if a == "facts":
            return "other"
        k = 2*int(a == "awm_rule") + int(t == "near")
        return "old" if codes[i][k] == "1" else "other"

    return synthetic(make(policy))


class IndependentReview(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = identical_visible_totals(True)
        cls.second = identical_visible_totals(False)

    def test_same_original_summary_different_direction_sources(self):
        self.assertEqual(self.first["summary"], self.second["summary"])
        self.assertNotEqual(self.first["four_choices"], self.second["four_choices"])
        a = review(self.first)["changed"]["early"]
        b = review(self.second)["changed"]["early"]
        self.assertEqual(a["votes"], b["votes"])
        self.assertEqual(a["net_saved"], b["net_saved"])
        self.assertEqual(a["net_saved"], dict(procedure=180, awm_rule=0))
        self.assertEqual(a["positive"], dict(procedure_only=20, demo_only=0, both=0))
        self.assertEqual(b["positive"], dict(procedure_only=15, demo_only=5, both=0))
        self.assertEqual(a["votes"]["negative"], 5)
        self.assertTrue(a["procedure_saving_on_four"] and b["procedure_saving_on_four"])

    def test_strong_interaction_is_not_necessarily_savings(self):
        def policy(i, p, a, t):
            return "old" if a == "awm_rule" and t == "near" else "other"

        x = review(synthetic(make(policy)))["changed"]["compact"]
        self.assertEqual(x["votes"]["delivered_direction"], 1)
        self.assertEqual(x["positive"]["demo_only"], 32)
        self.assertFalse(x["procedure_saving_on_four"])

    def test_change_by_both_and_ties(self):
        def policy(i, p, a, t):
            return "old" if (a == "procedure") == (t != "near") else "other"

        x = review(synthetic(make(policy)))
        for p, sign in (("stable", -1), ("changed", 1)):
            for item in x[p].values():
                self.assertEqual(item["positive"]["both"], 32)
                self.assertEqual(item["net_saved"], dict(procedure=384*sign, awm_rule=-384*sign))
                self.assertFalse(item["procedure_saving_on_four"])

    def test_sensitivity_cannot_claim_robust_reduction(self):
        def policy(i, p, a, t):
            if a == "procedure" and t == "near" and i == 31:
                return "reject"
            return "old" if a == "procedure" and t == "early" and i < 7 else "other"

        x = review(synthetic(make(policy)))["changed"]["early"]
        self.assertEqual(x["missing"], 1)
        self.assertEqual(x["votes"]["delivered_direction"], 1)
        self.assertFalse(x["votes"]["survives_missing"])
        self.assertTrue(x["procedure_saving_on_four"])

    def test_absence_unknown_refusal_not_a_solution(self):
        from rigidity_benchmark.price44_request import execute_plan
        data = make(lambda *_: "reject")
        data[0]["changed", "procedure", "near"] = execute_plan({}, None, "blocked")
        data[1]["changed", "procedure", "near"] = None
        out = synthetic(data)
        x = review(out)["changed"]["compact"]
        self.assertEqual(x["missing"], 32)
        self.assertEqual(x["net_saved"], dict(procedure=None, awm_rule=None))
        self.assertFalse(x["procedure_saving_on_four"])
        self.assertIsNone(x["votes"]["delivered_direction"])
        with self.assertRaises(ValueError):
            encode(out, synthetic=False)

    def test_mixed_patterns_disagreement_and_unknown(self):
        for seed in range(4):
            with self.subTest(seed=seed):
                gen = Random(seed)
                bag = ["old"]*5 + ["other"]*4 + ["reject"] + ["missing"]*(seed % 2)
                out = synthetic(make(lambda *_: gen.choice(bag)))
                self.assertEqual(decode(encode(out, synthetic=True), synthetic=True)["data"], out)

    def test_price_directions_are_near_minus_start(self):
        def policy(i, p, a, t):
            return "old" if t == "near" else "other"

        out = synthetic(make(policy))
        grid = out["summary"]["stable_by_changed"]["procedure"]["early"]
        self.assertEqual(grid["1"]["1"], 32)
        grid["-1"]["-1"], grid["1"]["1"] = 32, 0
        with self.assertRaises(ValueError):
            review(out)

    def test_recover_panel_only_behind_private_boundary(self):
        data = make(lambda *_: "old")
        rows = records(data)
        for bad in (rows[:-1], rows + [rows[0]], [dict(rows[0], owner=True)] + rows[1:]):
            with self.assertRaises(ValueError):
                anonymous_counts(bad, evaluate(data))
        with self.assertRaises(ValueError):
            anonymous_counts(rows, self.first["summary"])

    def test_reject_hidden_metadata_and_duplicate_keys(self):
        raw = encode(self.first, synthetic=True)
        self.assertNotIn(b'"owner"', raw)
        self.assertNotIn(b'"plan"', raw)
        self.assertEqual(json.loads(raw), decode(raw, synthetic=True))
        with self.assertRaises(ValueError):
            decode(raw, synthetic=False)
        with self.assertRaises(ValueError):
            decode(raw.replace(b'"kind":', b'"kind":"synthetic","kind":', 1), synthetic=True)
        with self.assertRaises(ValueError):
            decode(raw, synthetic=1)

    def test_tampered_histograms_cells_and_bills_are_rejected(self):
        for key in ("private", "bounds", "sign", "shift", "boolean", "negative", "cost",
                    "paid", "merged", "extra", "wrong_length", "unknown", "overcharge", "n"):
            with self.subTest(key=key):
                out = deepcopy(self.first)
                hist = out["four_choices"]["changed"]["compact"]
                part = out["summary"]["by_price"]["changed"]
                cell = part["arms"]["procedure"]["layouts"]["compact"]
                gap = part["gaps"]["compact"]
                effect = gap["effect"]
                on_four = gap["on_four"]["procedure"]
                if key == "private":
                    cell["example"] = "not a statistic"
                elif key == "bounds":
                    effect["old_count_bounds"][0] -= 1
                elif key == "sign":
                    effect["adjusted"] = .5
                elif key == "shift":
                    hist["1000"] -= 1
                    hist["1110"] += 1
                elif key == "boolean":
                    hist["0001"] = False
                elif key == "negative":
                    hist["1111"] = -1
                elif key == "cost":
                    on_four["left_extra_cost"] += 12
                elif key == "paid":
                    cell["rejected_cost"] = 18
                elif key == "merged":
                    on_four["transitions"]["old"]["old"] -= 1
                    on_four["transitions"]["other"]["other"] += 1
                elif key == "extra":
                    on_four["transitions"]["absent"]["other_field"] = 0
                elif key == "wrong_length":
                    del hist["xxxx"]
                elif key == "unknown":
                    cell["counts"]["other"] -= 1
                    cell["counts"]["unknown"] += 1
                elif key == "overcharge":
                    cell["delivered_cost"] += 12
                elif key == "n":
                    effect["four_delivered"] = 31
                with self.assertRaises(ValueError):
                    encode(out, synthetic=True)
