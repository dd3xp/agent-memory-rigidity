from copy import deepcopy
import json
from unittest import TestCase

from rigidity_benchmark.awm64_literals import _counts, bins, cues
from rigidity_benchmark.rollup43_request import NAMES, ORDERS


class LiteralTest(TestCase):
    def test_lone_names_and_symbol_boundaries(self):
        self.assertTrue(cues("A,B C/D E-F (G)")["all_names"])
        for fake in ("ABCDEFG", "Abc B C D E F G", "A B C D E F G2", "A B C D E F _G"):
            self.assertFalse(cues(fake)["all_names"])
        self.assertFalse(cues(" ".join(ORDERS) + "_")["both_orders"])
        self.assertFalse(cues(" ".join(ORDERS).upper())["both_orders"])
        with self.assertRaises(ValueError):
            cues(None)

    def test_keys_and_values_count_but_no_fabricated_concatenation(self):
        note = {"example": [dict(zip(NAMES, ORDERS * 4))]}
        self.assertTrue(all(cues(note).values()))
        self.assertFalse(cues(["replay_then_", "filter", ORDERS[1]])["both_orders"])

    def test_unreached_direct_swap_and_negative_cost(self):
        def row(plan, cost, delivered=True):
            return dict(plan=plan, cost=cost, delivered=delivered)
        a, b, bad = row("old", 34), row("new", 22), row(None, 0, False)
        cells = {(w, False): dict(facts=a, procedure=a) for w in (2, 8, 16)}
        cells.update({(2, True): dict(facts=a, procedure=b),
                      (8, True): dict(facts=bad, procedure=a),
                      (16, True): dict(facts=a, procedure=b)})
        part = _counts(cells, "old", "procedure")
        self.assertEqual((part["into"], part["away"], part["net_down"]), (1, 2, 1))
        self.assertEqual((part["strict_harm"], part["strict_reverse"], part["extra_bill"]), (0, 2, -24))
        cells[16, False] = dict(facts=b, procedure=a)
        self.assertEqual(_counts(cells, "old", "procedure")["strict_reverse"], 1)

    def test_complete_synthetic_panel_and_rejected_corruption(self):
        from tests.test_awm64_public import fixture
        from rigidity_benchmark.openness47_design import A, display
        plan, runs, _ = fixture()
        g = plan["main35"]
        r = deepcopy(runs["main35"])
        for i, (group, history) in enumerate(zip(g, r["histories"], strict=True)):
            bits = display(A, group["names"])
            concrete = dict(name="publish_rollup", args={n: ORDERS[int(b)] for n, b in zip(NAMES, bits)})
            note = "unreleased_material"
            history["notes"] = dict(facts=None, procedure=note if i % 2 else " ".join(NAMES),
                                    awm_lm=dict(content=note),
                                    awm_rule=dict(workflows=[dict(actions=[concrete])]))
        result = bins(g, r)
        self.assertNotIn(note, json.dumps(result))
        self.assertEqual(result["procedure"]["all_names"]["present"]["writers"], 16)
        self.assertEqual(result["awm_rule"]["both_orders"]["present"]["writers"], 32)
        history["notes"]["procedure"] = None
        with self.assertRaises(ValueError):
            bins(g, r)
        history["notes"]["procedure"] = note
        concrete["args"]["A"] = ORDERS[1-ORDERS.index(concrete["args"]["A"])]
        with self.assertRaises(ValueError):
            bins(g, r)
