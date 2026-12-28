"""All actions are synthetic. The paired counterexample controls the mirror tables."""

from copy import deepcopy
from itertools import product
from unittest import TestCase

from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from rigidity_benchmark.rollup_cue_edges import AXES, _links, _match, edges
from rigidity_benchmark.rollup_cue_mirrors import mirrors
from rigidity_benchmark.rollup_cue_score import aggregate
from tests.test_rollup_cues import fixture


# Columns are (changed price, swapped names, reordered rows), in binary order.
ONE = ("AAABBABA", "BABAAAAB")
THREE = ("BAAAAABB", "AABBBAAA")
GRID = tuple(product((False, True), repeat=3))


def model(groups, pair):
    output = {}
    for g in groups:
        i = g["owner"] - 1
        price = fixture(g, lambda p, n, r: p)
        memory = price
        if i < 8:
            plan = dict(zip(GRID, pair[i % 2], strict=True))
            memory = fixture(g, lambda p, n, r: plan[p, n, r] == "B")
        output[i+1] = dict(facts=price, procedure=memory, awm_rule=price)
    return output


class EdgesTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = replica()["schedule"]
        cls.one, cls.three = [model(cls.groups, pair) for pair in (ONE, THREE)]

    def test_main_and_price_mirror_outputs_coincide(self):
        a, b = [aggregate(self.groups, panels) for panels in (self.one, self.three)]
        self.assertEqual(a, b)
        self.assertTrue(a["name_screen_passed"] and a["joint_directions_positive"])
        self.assertEqual(a["differences"]["procedure_vs_facts"]["bill_difference"], 384)
        self.assertEqual(mirrors(self.groups, self.one), mirrors(self.groups, self.three))
        for x, y in zip(ONE, THREE, strict=True):
            for k in (0, 4):
                self.assertEqual(x[k:k+4].count("A"), y[k:k+4].count("A"))

    def test_which_change_flips_more_answers_reverses(self):
        for panels, want in ((self.one, ((8, 0), (8, 16))), (self.three, ((16, 8), (0, 8)))):
            result = edges(self.groups, panels)
            for ref in ("facts", "awm_rule"):
                a = result["procedure_vs_"+ref]
                self.assertEqual(a["complete"], 32)
                for key, expected in zip(("name", "position"), want, strict=True):
                    both = a["axes"][key]
                    self.assertEqual(both["complete"], both["observed"])
                    row = both["complete"]
                    self.assertEqual(row["joint"], 128)
                    self.assertEqual((row["focus"]["aligned"], row["focus"]["opposite"]), expected)
                    self.assertEqual(row["only_focus"], sum(expected))
                    self.assertEqual(row["reference"]["flips"], 0)

    def test_exhaust_all_fully_delivered_policies(self):
        price = {c: ((-1)**c[0], 22) for c in GRID}
        for choices in product((-1, 1), repeat=8):
            action = {c: (y, 28-6*y*(-1)**c[0]) for c, y in zip(GRID, choices, strict=True)}
            summary = _match([(action, price)])
            for axis, name in enumerate(AXES):
                links = list(_links(axis))
                self.assertTrue(all([k for k in range(3) if x[k] != y[k]] == [axis] for x, y in links))
                row = summary["axes"][name]["complete"]
                flips = sum(action[x][0] != action[y][0] for x, y in links)
                self.assertEqual(row["focus"]["flips"], flips)
                self.assertEqual(row["only_focus"]+row["both_flip"], flips)
                self.assertEqual(row["reference"]["flips"], 4 if axis == 0 else 0)
                if axis == 0:
                    self.assertEqual(row["opposite_flips"], row["focus"]["opposite"])

    def test_missing_endpoint_takes_priority_over_known_miss(self):
        panels = deepcopy(self.one)
        panels[1]["procedure"][False, False, False] = None
        panels[1]["facts"][False, True, False] = execute_plan({}, None, "invalid")
        current = edges(self.groups, panels)
        target = current["procedure_vs_facts"]
        self.assertEqual(target["complete"], 31)
        for name, axis in target["axes"].items():
            row = axis["observed"]
            self.assertEqual(row["unknown"], 1)
            self.assertEqual(row["miss"], int(name != "name"))
            self.assertEqual(row["joint"], 127-int(name != "name"))
            self.assertEqual(axis["complete"]["joint"], 124)
        self.assertEqual(current["awm_rule_vs_facts"]["axes"]["name"]["observed"]["miss"], 1)

    def test_rejects_inconsistent_price_or_repeated_owner(self):
        panels = deepcopy(self.one)
        panels[1]["procedure"][False, False, False]["cost"] += 1
        with self.assertRaises(ValueError):
            edges(self.groups, panels)
        with self.assertRaises(ValueError):
            edges(self.groups[1:]+self.groups[1:2], self.one)
