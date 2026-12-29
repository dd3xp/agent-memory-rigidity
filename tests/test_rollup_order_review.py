"""Offline synthetic panels. All private decisions stay out of the release format."""
from copy import deepcopy
from itertools import product
import json
from random import Random
from unittest import TestCase

from research import rollup_order_public as public
from research.rollup_order_review import FIRST, review
from rigidity_benchmark import rollup_order_design as study, rollup_order_pairs as scored
from rigidity_benchmark.price44_request import execute_plan
from tests.test_rollup_binding_holdout import example
from tests.test_rollup_order import outcome


def empty(g, h):
    h["old"] = [execute_plan(study.env.task(g, old=i), None, "invalid") for i in (0, 1)]
    h["notes"]["awm_rule"] = None


class AnonymousReview(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = "b"*64
        cls.plan = study.candidate(cls.seed, synthetic=True)
        cls.groups = cls.plan["groups"]
        cls.facts = [g["owner"] for g in cls.groups if g["control"] == "facts"]
        cls.completed = [example(g) for g in cls.groups]
        cls.cache = {}
        for g, p in product(cls.groups, study.PRICES):
            low, high = ("old", "other") if p == "stable" else ("other", "old")
            for x, s in zip("LHRN", (low, high, "rejected", "absent"), strict=True):
                cls.cache[g["owner"], p, x] = outcome(g, p, s)

    def suite(self, changes=None, unwritten=(), failed=()):
        changes = changes or {}
        histories = deepcopy(self.completed)
        panels = {i: {} for i in range(1, 37)}
        for i in failed:
            empty(self.groups[i-1], histories[i-1])
        for i in unwritten:
            histories[i-1]["notes"]["procedure"] = None
        rows = []
        for entry in self.plan["sequence"]:
            i = entry["owner"]
            if i in unwritten or i in failed:
                continue
            p, a, k = entry["cell"]
            category = changes.get((i, p, a), "LLL")[study.POSITIONS.index(k)]
            val = self.cache[i, p, category]
            panels[i][p, a, k] = val
            rows.append(dict(entry, result=val))
        summary = scored.evaluate(self.plan, self.seed, histories, panels, synthetic=True)
        return rows, summary

    def check_counts(self, *args, **kwargs):
        rows, reference = self.suite(*args, **kwargs)
        data = public.anonymous_counts(rows, reference)
        raw = public.encode(data, synthetic=True)
        packet = public.decode(raw, synthetic=True)
        self.assertEqual(raw, public.encode(packet["data"], synthetic=True))
        rebuilt = review(packet["data"])
        self.assertEqual(rebuilt["science"], reference)
        return data, rebuilt

    def test_independent_reconstruction_including_rejections_and_holes(self):
        for seed in range(4):
            r = Random(seed)
            cells = {}
            for g in self.groups:
                for p, a in product(study.PRICES, ("procedure", g["control"])):
                    cells[g["owner"], p, a] = "".join(r.choices("LHRN", k=3))
            data, checked = self.check_counts(cells, unwritten=(1, 3), failed=(1, 2))
            self.assertEqual((checked["both_missing"], checked["science"]["withheld"]), (1, 36))
            self.assertEqual(len(data["layers"]), 2)

    def test_empty_panels_and_empty_stratum(self):
        for skipped in (self.facts, list(range(1, 37))):
            _, result = self.check_counts(unwritten=skipped)
            primary = result["science"]["primary"]
            self.assertEqual(primary["planned_net_bounds"], [-len(skipped), len(skipped)])
            self.assertIsNone(primary["test"])
            self.assertEqual(result["diagnostic"]["facts"]["all_histories"]["histories"], 0)
            if len(skipped) == 36:
                self.assertIsNone(primary["rate"])
                self.assertIsNone(primary["delivery_drop"])
                self.assertIsNone(primary["fewer_costly_on_common"])

    def test_refusals_and_no_actions_have_distinct_costs(self):
        changes = {(i, "changed", "procedure"): "HLL" for i in range(1, 6)}
        changes[6, "changed", "procedure"] = "LRL"
        changes[7, "changed", "procedure"] = "LNL"
        _, checked = self.check_counts(changes)
        science = checked["science"]
        m = science["primary"]
        self.assertEqual(m["test"]["two_sided_p"], .453125)
        self.assertTrue(m["delivery_drop"] and m["fewer_costly_on_common"])
        move = science["procedure"]["prices"]["changed"]["moves"][FIRST]
        paid = self.cache[6, "changed", "R"]["cost"]
        self.assertEqual((move["left_extra_cost"], move["base_saved"], move["more_delivered"]),
                         (60, 104-paid, -2))

    def test_calibration_of_signs_and_no_joint_delivery(self):
        for pos, expected in [("HLL", "improved"), ("LHL", "worsened"), ("RNL", "undetermined")]:
            k = 36 if pos == "RNL" else 6
            _, checked = self.check_counts({(i, "changed", "procedure"): pos for i in range(1, k+1)})
            m = checked["science"]["primary"]
            self.assertEqual(m["direction"], expected)
            if k == 6:
                self.assertEqual(m["test"]["two_sided_p"], .03125)
            else:
                self.assertIsNone(m["test"])
                self.assertIsNone(m["fewer_costly_on_common"])

    def test_same_registered_tables_do_not_identify_shared_rescues(self):
        results = []
        for coincident in (False, True):
            changes = {}
            for j, i in enumerate(self.facts[:12]):
                changes[i, "changed", "procedure"] = "HLL" if j < 6 else "HHL"
                changes[i, "changed", "facts"] = "HLL" if (j < 6) == coincident else "LLL"
            _, checked = self.check_counts(changes)
            results.append(checked)
        self.assertEqual(results[0]["science"], results[1]["science"])
        self.assertEqual(results[0]["science"]["primary"]["test"]["two_sided_p"], .03125)

        def source(result):
            v = result["diagnostic"]["facts"]["both_stable_low"]["costly_to_low"]
            return v["comparator_low_both"], v["comparator_same_move"]

        self.assertEqual([source(r) for r in results], [(6, 0), (0, 6)])

    def test_stable_price_guard_does_not_redefine_primary(self):
        a, b, c, d = self.facts[:4]
        changes = {(i, "changed", "procedure"): "HLL" for i in (a, b, c, d)}
        changes[a, "stable", "procedure"] = "RLL"
        changes[b, "stable", "facts"] = "LHL"
        changes[c, "changed", "facts"] = "RLL"
        changes[d, "changed", "facts"] = "LHL"
        _, result = self.check_counts(changes)
        info = result["diagnostic"]["facts"]
        self.assertEqual(result["science"]["primary"]["net"], 4)
        self.assertEqual(info["all_histories"]["costly_to_low"]["total"], 4)
        subset = info["both_stable_low"]["costly_to_low"]
        self.assertEqual((subset["total"], subset["comparator_missed"], subset["comparator_opposite"]),
                         (2, 1, 1))

    def test_paying_the_low_price_does_not_imply_delivery(self):
        group = self.groups[0]
        job = study.env.task(group, item=dict(width=2, changed=False))
        result = execute_plan(job, study.env.display("1110000", group["names"]), "submitted")
        self.assertEqual(public._outcome(result), ("R", 22))
        with self.assertRaises(ValueError):
            public._outcome(dict(result, cost=24))

    def test_cross_price_masks_must_match_low_deliveries(self):
        data, _ = self.check_counts()
        bad = deepcopy(data)
        part = bad["layers"]["facts"]["procedure"]
        part["low_by_price"][7] = [0]*8
        part["low_by_price"][0][-1] = 18
        with self.assertRaises(ValueError):
            review(bad)

    def test_private_records_fail_closed(self):
        rows, reference = self.suite()
        original = rows[0]
        for field in [dict(result=None), dict(owner=True), dict(result=dict(original["result"], cost=34)),
                      dict(slot="formal-0001"), dict(cell=["changed", "procedure", "other"]),
                      dict(result=dict(original["result"], operations=True)), dict(extra="unwanted")]:
            with self.assertRaises(ValueError):
                public.anonymous_counts([dict(original, **field), *rows[1:]], reference)
        for incorrect in [rows[1:], rows[::-1], rows+[rows[-1]], [r for r in rows if r["owner"] != 5]]:
            with self.assertRaises(ValueError):
                public.anonymous_counts(incorrect, reference)
        for wrong in [dict(reference, observed=0), dict(reference, private_transport={}),
                      dict(reference, no_workflow=False), dict(reference, eligible=36.0)]:
            with self.assertRaises(ValueError):
                public.anonymous_counts(rows, wrong)

    def test_publication_has_closed_schema_no_raw_fields(self):
        data, _ = self.check_counts()
        raw = public.encode(data, synthetic=True)
        for forbidden in ("formal-", "owner", "cell", "slot", "plan", "charges", "result", "totals"):
            self.assertNotIn('"'+forbidden, raw.decode())
        for mode in (False, None, 1):
            with self.assertRaises(ValueError):
                public.decode(raw, synthetic=mode)
        invalid = [raw.replace(b'"no_success":0', b'"no_success":0,"no_success":0'),
                   raw.replace(b'"no_success":0', b'"no_success":false'),
                   raw.replace(b'"no_success":0', b'"no_success":0.0'),
                   raw.replace(b'"order-v69"', b'"context-v68"'),
                   raw.replace(b'"procedure":', b'"leak":1,"procedure":')]
        for altered in invalid:
            self.assertNotEqual(altered, raw)
            with self.assertRaises(ValueError):
                public.decode(altered, synthetic=True)

    def test_wrong_margins_tariffs_and_subset_allocation(self):
        data, _ = self.check_counts()

        def change(path, new_value):
            value = deepcopy(data)
            obj = value["layers"]["facts"]
            for x in path[:-1]:
                obj = obj[x]
            obj[path[-1]] = new_value
            with self.assertRaises(ValueError):
                public.encode(value, synthetic=True)

        change(["comparator", "stable", "outcomes", 0], True)
        change(["procedure", "changed", "outcomes", 0], 17)
        change(["procedure", "changed", "rejected_fees", 1], 22)
        change(["comparator", "low_by_price", 7], [18]+[0]*7)
        change(["control_to_self", "changed", "near", 0], [0, 18, 0, 0])
        change(["diagnostic", "both_stable_low", 0], [17, 1]+[0]*7)
        change(["diagnostic", "remaining", 0, 0], 1)
        obj = data["layers"]["facts"]["diagnostic"]
        obj["both_stable_low"], obj["remaining"] = obj["remaining"], obj["both_stable_low"]
        with self.assertRaises(ValueError):
            public.decode(json.dumps(dict(format="order-v69", kind="synthetic", data=data)), synthetic=True)
