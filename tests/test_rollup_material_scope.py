"""Public practice geometry and invented notes, with no sampling or inference."""

from collections import Counter
from copy import deepcopy
from itertools import product
import json
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark import rollup_material_scope as scope
from rigidity_benchmark.awm64_design import MODELS, replica
from rigidity_benchmark.awm64_trial import heldout
from tests.test_rollup_workflow_tag import sample


class ScopeCheck(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sheet = replica()["schedule"]

    def test_each_code_occurs_ten_or_eleven_times(self):
        self.assertEqual(len(scope.extra_pairs()), 6)
        for pair in scope.extra_pairs():
            orders = scope.ORDERS*5 + pair
            self.assertEqual(len(orders), 32)
            for role in scope.LABELS:
                counts = Counter(o.index(role) for o in orders)
                self.assertEqual(sorted(counts.values()), [10, 11, 11])
        self.assertEqual(scope.fixed_digit_bound(), (-1, 1))

    def test_every_public_layout_and_codebook_keeps_the_original_bodies(self):
        checked = 0
        for group, changed in product(self.sheet, (False, True)):
            history = sample(group)
            original = deepcopy(history)
            for order in scope.ORDERS:
                requests = scope.packet(group, history, changed, order)
                for arm, bodies in requests.items():
                    item = dict(width=2, changed=changed, slot="design-only", arm=arm)
                    target, _ = heldout(group, history, item, MODELS["main35"])
                    for role, raw in bodies.items():
                        outer = json.loads(raw)
                        part = outer["contents"][0]["parts"][0]
                        body = json.loads(part["text"])
                        code = body.pop("historical_material_category")
                        legend = body.pop("category_key")
                        self.assertEqual(order[code-1], role)
                        self.assertEqual(legend[str(code)], scope.LABELS[role])
                        part["text"] = canonical(body).decode()
                        self.assertEqual(canonical(outer), target.wire_bytes())
                        checked += 1
            self.assertEqual(history, original)
        self.assertEqual(checked, 32*2*6*9)

    def test_everything_except_the_category_digit_is_fixed(self):
        group = self.sheet[0]
        history = sample(group)
        history["notes"]["procedure"] = 'A synthetic note containing "category_key" and 1 2 3.'
        for mapping in scope.packet(group, history, True, scope.ORDERS[-1]).values():
            single = [chars for chars in zip(*mapping.values(), strict=True) if len(set(chars)) > 1]
            self.assertEqual(single, [(49, 50, 51)])

    def test_reject_another_observation_or_success_charge(self):
        g = self.sheet[0]
        for field in ("observation", "outcome"):
            h = sample(g)
            h["notes"]["awm_rule"]["workflows"][0][field] = {}
            with self.assertRaises(ValueError):
                scope.packet(g, h, True, scope.ORDERS[0])

    def test_keep_original_success_selection_when_known(self):
        g = self.sheet[0]
        scope.check_practice(dict(g, pick=0), sample(g))
        with self.assertRaises(ValueError):
            scope.check_practice(dict(g, pick=1), sample(g))

    def test_reject_missing_note_invalid_price_or_duplicate_roles(self):
        g = self.sheet[1]
        h = sample(g)
        h["notes"]["procedure"] = ""
        for history, changed, key in ((h, True, scope.ORDERS[0]), (sample(g), 1, scope.ORDERS[0]),
                                      (sample(g), False, ("method", "record", "record"))):
            with self.assertRaises(ValueError):
                scope.packet(g, history, changed, key)
