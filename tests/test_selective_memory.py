"""Independent checks for task cues and whole-cell selection on v64."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import practice_cue as design
from research.paper import selective_memory as score


class TestSelectiveMemory(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = score.calculate()
        cls.groups = design.awm64_design.replica()["schedule"]

    def test_snapshot_and_scope(self):
        p = Path(score.__file__).with_name("selective-memory.json")
        self.assertEqual(json.loads(p.read_bytes()), self.report)
        self.assertEqual(self.report["procedure_cells"], {
            "midpoint": ["1-changed", "1-stable"],
            "same_prices": sorted(f"{w}-stable" for w in (1, 2, 8, 16)),
            "either": sorted(["1-changed"] + [f"{w}-stable" for w in (1, 2, 8, 16)]),
        })

    def test_only_visible_fields_needed_and_order_irrelevant(self):
        def trim(job, reverse):
            rows = [{k: x[k] for k in ("stream", "volume", "prices")} for x in job["streams"]]
            return {"streams": rows[::-1] if reverse else rows}

        for g in self.groups:
            exercises = [trim(design.jobs.task(g, old=i), bool(i)) for i in range(2)]
            for w, changed in product((1, 2, 8, 16), (False, True)):
                job = trim(design.jobs.task(g, item=dict(width=w, changed=changed)), changed)
                self.assertEqual(design.read_cues(exercises, job), (not changed, w == 1))

    def test_inconsistent_inputs_are_not_classified(self):
        old = design.lessons(self.groups[0], 1)
        bad = deepcopy(old)
        bad[1]["streams"][0]["prices"] = {}
        with self.assertRaises(ValueError):
            design.read_cues(bad, old[0])
        bad = deepcopy(old[0])
        bad["streams"][1] = bad["streams"][0]
        with self.assertRaises(ValueError):
            design.read_cues(old, bad)

    def test_placebos_move_the_match_without_changing_practice_answer(self):
        for w, summary in self.report["practice_design_counts"].items():
            self.assertEqual(summary["matches_by_width"][w], 64)
            self.assertEqual(summary["forced_matches"], 64 if w == "1" else 0)
            self.assertEqual(summary["multiple_matches"], 0 if w == "1" else 64)
            for k in ("show_when_costly", "hide_when_optimal"):
                self.assertEqual(summary[k], 0 if w == "1" else 32)
        # Independent amount-only enumeration. All choices satisfying the old
        # target must still pass the volume test for all four synthetic histories.
        for g in self.groups:
            before = deepcopy(g)
            for i in range(2):
                amounts = g["old"][i]
                target = amounts[0] + amounts[1] + amounts[5]
                proposals = [bits for bits in product((0, 1), repeat=7)
                             if sum(x * b for x, b in zip(amounts, bits)) == target]
                self.assertEqual(proposals, [(1, 1, 0, 0, 0, 1, 0)])
                for w in (1, 2, 8, 16):
                    q = design.lessons(g, w)[i]
                    selected = {g["names"][k] for k in (0, 1, 5)}
                    self.assertEqual(sum(r["volume"] for r in q["streams"]
                                         if r["stream"] in selected), 44)
            self.assertEqual(g, before)

    def test_observed_accounts(self):
        # Independent transcription: observations, deliveries, bill, costly old.
        rows = {
            "facts": ((256, 251, 6016, 0), (256, 252, 6034, 1)),
            "procedure": ((255, 255, 6002, 0), (256, 254, 6228, 18)),
            "same_prices": ((256, 253, 6020, 0), (256, 252, 6036, 1)),
            "midpoint": ((256, 254, 6028, 0), (256, 253, 6032, 1)),
            "either": ((256, 256, 6032, 0), (256, 252, 6032, 1)),
            "awm_lm": ((255, 254, 6002, 0), (256, 249, 6040, 0)),
            "awm_rule": ((256, 255, 6020, 0), (256, 249, 6038, 0)),
        }
        for name, pair in rows.items():
            for model, expected in zip(("3.1", "3.5"), pair):
                t = self.report["models"][model][name]
                a = t["observed"]
                self.assertEqual((a["observed"], a["delivered"], a["paid"], t["costly_old"]), expected)
                self.assertEqual(t["changed_multi_observed"],
                                 95 if model == "3.1" and name == "procedure" else 96)

    def test_paired_gains_and_losses(self):
        mid = self.report["models"]["3.5"]["midpoint"]["versus"]
        self.assertEqual(mid["procedure"], dict(paired=256, both=252, gained=1, lost=2,
                         joint_bill_gap=-200, unmatched_delivery_gap=-22, failed_bill_gap=26))
        self.assertEqual(mid["facts"], dict(paired=256, both=251, gained=2, lost=1,
                         joint_bill_gap=0, unmatched_delivery_gap=22, failed_bill_gap=-24))
        union = self.report["models"]["3.1"]["either"]["versus"]
        self.assertEqual(union["facts"]["gained"], 5)
        self.assertEqual((union["procedure"]["paired"], union["procedure"]["joint_bill_gap"]),
                         (255, 8))

    def test_unknowns_and_shared_draws(self):
        model = self.report["models"]["3.1"]
        self.assertEqual(model["procedure"]["loss_bounds"], [6022, 6058])
        self.assertEqual(model["awm_lm"]["loss_bounds"], [6042, 6078])
        self.assertEqual(model["either"]["loss_bounds"], [6032, 6032])
        arms = dict.fromkeys(score.SETTINGS, "procedure")
        ledger = score.accounts()["3.1"][0]
        scenarios = score.possible_losses(ledger, {"a": arms, "b": arms},
                                         {s: score.score_support(s) for s in score.HOLE.values() if s})
        values = {(r["a"].at(20), r["b"].at(20)) for r in scenarios}
        self.assertTrue(all(a == b for a, b in values))
        self.assertEqual({a for a, _ in values}, {6022, 6024, 6036, *range(6042, 6060, 2)})

    def test_binary_selector_optimality_interval(self):
        # Entries ordered as changed multi, changed single, stable multi, stable single.
        facts = [(2132, 2), (1086, 1), (2114, 0), (702, 1)]
        proc = [(2328, 0), (1082, 1), (2114, 1), (704, 0)]
        actual = self.report["complete_35_by_same_price_and_midpoint"]
        for row, (x, y), (a, b) in zip(sorted(actual), facts, proc):
            self.assertEqual(actual[row]["self_minus_facts"], {"bill": a - x, "unfilled": b - y})
        for penalty in (0, 1, 2, Fraction(5, 2), 20, 97, 98, 99, 196):
            losses = {}
            for flags in product((False, True), repeat=4):
                costs = [p if f else a for a, p, f in zip(facts, proc, flags)]
                losses[flags] = sum(c + penalty * m for c, m in costs)
            best = [k for k, v in losses.items() if v == min(losses.values())]
            midpoint = (False, True, False, True)
            self.assertEqual(midpoint in best, 2 <= penalty <= 98)
            self.assertEqual(best == [midpoint], 2 < penalty < 98)
