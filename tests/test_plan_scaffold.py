from collections import Counter
from itertools import permutations, product
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.plan_scaffold import (
    CHECKLIST, WIDTHS, cell, examples, layouts, normalized, outline, sign_tail,
)


class ScaffoldTest(unittest.TestCase):
    def test_every_source_changes_both_arguments_without_changing_examples(self):
        for x in range(4):
            left, right = x, x ^ 3
            for reverse in (False, True):
                a, b = examples(x, reverse)
                self.assertEqual({a, b, left, right}, set(range(4)))
                for now in (left, right):
                    self.assertEqual({a ^ now, b ^ now}, {1, 2})
        for bad in (True, 4, -1, "0"):
            with self.assertRaises(ValueError):
                examples(bad, True)

    def test_all_288_balanced_displays(self):
        options = layouts()
        self.assertEqual(len(set(options)), 12)
        for p in permutations(range(4)):
            for t in options:
                n = Counter()
                for i in range(4):
                    for w in WIDTHS:
                        x = cell(i, w, p)
                        n["width", w, x] += 1
                        n["row", i, x] += 1
                        n["first", x, w in t[i]] += 1
                self.assertEqual(Counter(n.values()), {1: 32, 2: 8})
        with self.assertRaises(ValueError):
            cell(0, 3, (1, 1, 2, 3))

    def test_conditional_randomization_matches_direct_swaps(self):
        for n in range(10):
            for g in range(n+1):
                n_extreme = sum(abs(sum(v)) >= abs(2*g - n) for v in product((-1, 1), repeat=n))
                self.assertEqual(sign_tail(g, n-g), n_extreme/(2**n))
        self.assertGreater(sign_tail(5, 0), .05)
        self.assertLessEqual(sign_tail(6, 0), .05)
        for bad in [(-1, 3), (32, 1), (True, 2), (3, 7.0)]:
            with self.assertRaises(ValueError):
                sign_tail(*bad)

    def test_require_exact_treatment_and_no_other_change(self):
        facts = [{"a": 1}, {"b": 2}]
        class Request:
            def __init__(self, views):
                self.content = dict(current_catalog=dict(current_view_contract=views), state=dict(actions_left=19),
                                    decisions_left=1, historical_facts=facts)

            def wire(self):
                return canonical(dict(contents=[dict(parts=[dict(text=canonical(self.content).decode())])]))

        def signatures(req, note=None, enabled=True):
            return normalized(req.wire(), facts, note, enabled)

        x = outline(Request("one"), True)
        y = outline(Request("one"), False)
        y.content["saved_experience"] = "dummy"
        self.assertEqual(signatures(x), signatures(y, "dummy", False))
        z = outline(Request("two"), True)
        self.assertNotEqual(signatures(z)[0], signatures(x)[0])
        self.assertEqual(signatures(z)[1], signatures(x)[1])
        z.content["side_channel"] = True
        self.assertNotEqual(signatures(z)[1], signatures(x)[1])
        with self.assertRaises(ValueError):
            outline(x, True)
        with self.assertRaises(ValueError):
            signatures(y, None, False)
        x.content["completion_checklist"] = list(reversed(CHECKLIST))
        with self.assertRaises(ValueError):
            signatures(x)
