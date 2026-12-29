"""Offline synthetic v69 tests. No entropy, raw practice texts or providers."""

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import groupby, permutations, product
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark import rollup_order_design as study, rollup_order_pairs as pairs
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import execute_plan
from tests.test_rollup_binding_holdout import example, profiles
from tests.test_rollup_workflow_tag import body


def outcome(g, price, state):
    job = study.env.task(g, item=dict(width=2, changed=study.PRICES[price]))
    if state == "absent":
        return execute_plan(job, None, "invalid")
    bits = {"old": study.env.A, "other": study.env.B, "rejected": "0000000"}[state]
    return execute_plan(job, study.env.display(bits, g["names"]), "submitted")


class ReorderedEpisode(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = "1" * 64
        cls.plan = study.candidate(cls.seed, synthetic=True)
        cls.groups = cls.plan["groups"]
        cls.histories = [example(g) for g in cls.groups]

    def test_no_historical_geometry_reuse(self):
        original = replica()["schedule"]

        def targets(groups):
            return {study.env.task(g, item=dict(width=2, changed=True))["target"] for g in groups}

        def amounts(groups):
            return {tuple(sorted(v)) for g in groups for v in [g["amounts"], *g["old"]]}

        for fn, n in [(amounts, 108), (targets, 36), (lambda gs: set(profiles(gs)), 36)]:
            keys = fn(self.groups)
            self.assertEqual(len(keys), n)
            self.assertTrue(keys.isdisjoint(fn(original)))
        self.assertGreater(len({g["names"][4] for g in self.groups}), 1)

    def test_plan_integrity(self):
        altered = deepcopy(self.plan)
        altered["sequence"].reverse()
        for wrong in (altered, dict(self.plan, synthetic=False)):
            with self.assertRaises(ValueError):
                study.validate(wrong, self.seed, synthetic=True)
        with self.assertRaises(ValueError):
            study.validate(self.plan, "2"*64, synthetic=True)
        self.assertEqual((study.SLOTS, study.ATTEMPTS), (540, 594))

    def test_assignment_visit_and_order_balance(self):
        slots = [s for g in self.groups for s in (*g["practice"], g["writing"]["procedure"])]
        slots += [r["slot"] for r in self.plan["sequence"]]
        self.assertEqual(slots, [f"formal-{i:04}" for i in range(1, 541)])
        picks = Counter((g["control"], g["pick"]) for g in self.groups)
        self.assertEqual(picks, Counter({k: 9 for k in product(study.CONTROLS, (0, 1))}))
        owners, orders, visits, totals, adj = Counter(), defaultdict(list), Counter(), Counter(), Counter()
        for g in self.groups:
            series = list(map(tuple, g["visits"]))
            self.assertCountEqual(series, study.BLOCKS)
            adj.update(zip(series, series[1:]))
        self.assertEqual(adj, Counter({k: 9 for k in permutations(study.BLOCKS, 2)}))

        def key(r):
            return r["owner"], *r["cell"][:2]

        for i, ((k, price, arm), items) in enumerate(groupby(self.plan["sequence"], key)):
            visit = i // 36
            self.assertEqual(visit, owners[k])
            owners[k] += 1
            g = self.groups[k-1]
            block = (price, "control" if arm == g["control"] else arm)
            self.assertEqual(list(block), g["visits"][visit])
            orders[g["control"], block].append(tuple(r["cell"][2] for r in items))
            visits[visit, g["control"], block] += 1
            totals[visit, block] += 1
        self.assertEqual((len(orders), len(visits), len(totals)), (8, 32, 16))
        self.assertEqual(set(totals.values()), {9})
        self.assertEqual(set(visits.values()), {4, 5})
        for stream in orders.values():
            self.assertCountEqual(stream, list(permutations(study.POSITIONS))*3)

    def freeze(self, histories):
        return study.materialize(self.plan, self.seed, histories, synthetic=True)

    def test_only_relocated_and_reversed_on_the_wire(self):
        before = canonical(self.histories)
        status, jobs, held = self.freeze(self.histories)
        self.assertEqual((len(status), len(jobs), held), (36, 432, []))
        self.assertEqual(len({req.wire_bytes() for req, *_ in jobs}), 432)
        cells = defaultdict(dict)
        for req, k, (price, position), arm in jobs:
            cells[k, price, arm][position] = body(req.wire_bytes())
        self.assertEqual(len(cells), 144)
        for (k, price, arm), trio in cells.items():
            a, b, c = [trio[x] for x in study.POSITIONS]
            duplicate, note = b["saved_experience"]
            self.assertEqual(a["historical_facts"], [*b["historical_facts"], duplicate])
            self.assertEqual(a["saved_experience"], [note])
            self.assertEqual(dict(b, saved_experience=[note, duplicate]), c)
            self.assertEqual(a["job"], b["job"])
            self.assertEqual(note["material"] is None, arm == "facts")
        self.assertEqual(canonical(self.histories), before)
        with self.assertRaises(ValueError):
            study.check_reverse(b, b)
        with self.assertRaises(ValueError):
            study.check_reverse(b, dict(c, extra="unregistered"))

    def test_no_word_filter_or_reassignment(self):
        histories = deepcopy(self.histories)
        histories[0]["notes"]["procedure"] = None
        histories[1]["notes"]["procedure"] = "H or no stream names."
        histories[2]["notes"]["awm_rule"] = None
        histories[2]["old"] = [execute_plan(study.env.task(self.groups[2], old=i), None, "invalid")
                               for i in range(2)]
        status, jobs, held = self.freeze(histories)
        self.assertEqual([k for k, x in status.items() if not x["eligible"]], [1, 3])
        self.assertEqual(len(held), 24)
        self.assertEqual([r.slot for r, *_ in jobs],
                         [r["slot"] for r in self.plan["sequence"] if r["owner"] not in (1, 3)])

    def baseline(self):
        panels = {}
        for g in self.groups:
            cells = product(study.PRICES, ("procedure", g["control"]), study.POSITIONS)
            panels[g["owner"]] = {(p, a, k): outcome(g, p, "other" if p == "changed" else "old")
                                  for p, a, k in cells}
        return panels

    def scores(self, panels, histories=None):
        return pairs.evaluate(self.plan, self.seed, histories or self.histories, panels, synthetic=True)

    def test_rejection_is_not_a_cheap_success(self):
        panels = self.baseline()
        for k in range(1, 6):
            panels[k]["changed", "procedure", "early"] = outcome(self.groups[k-1], "changed", "old")
        for k in (6, 7):
            panels[k]["changed", "procedure", "near"] = outcome(self.groups[k-1], "changed", "rejected")
        scores = self.scores(panels)
        main = scores["primary"]
        self.assertEqual(main["test"]["two_sided_p"], 0.453125)
        self.assertEqual(main["planned_net_bounds"], [3, 3])
        self.assertTrue(main["delivery_drop"] and main["fewer_costly_on_common"])
        effect = scores["procedure"]["prices"]["changed"]["moves"]["early-near"]
        self.assertEqual((effect["better"], effect["worse"], effect["left_extra_cost"]), (5, 2, 60))
        self.assertEqual(effect["base_saved"], 60 + 44 - 2*panels[6]["changed", "procedure", "near"]["cost"])
        self.assertEqual(effect["more_delivered"], -2)

    def test_signs_threshold_and_cross_price(self):
        panels = self.baseline()
        self.assertIsNone(self.scores(panels)["primary"]["test"])
        for pos, result in (("early", "improved"), ("near", "worsened")):
            panels = self.baseline()
            for k in range(1, 7):
                panels[k]["changed", "procedure", pos] = outcome(self.groups[k-1], "changed", "old")
                panels[k]["stable", "procedure", pos] = outcome(self.groups[k-1], "stable", "absent")
                if k == 5:
                    self.assertEqual(self.scores(panels)["primary"]["direction"], "undetermined")
            out = self.scores(panels)
            self.assertEqual(out["primary"]["direction"], result)
            sign = "1" if pos == "early" else "-1"
            self.assertEqual(out["procedure"]["stable_by_changed"]["early-near"][sign][sign], 6)

    def test_missing_practices_and_corrupt_evidence(self):
        histories, data = deepcopy(self.histories), self.baseline()
        histories[4]["notes"]["procedure"] = None
        with self.assertRaises(ValueError):
            self.scores(data, histories)
        data[5] = {}
        s = self.scores(data, histories)
        self.assertEqual((s["observed"], s["withheld"], s["primary"]["planned_net_bounds"]),
                         (420, 12, [-1, 1]))
        data[1]["changed", "procedure", "near"] = None
        with self.assertRaises(ValueError):
            self.scores(data, histories)
        data[1]["changed", "procedure", "near"] = dict(outcome(self.groups[0], "changed", "old"), cost=22)
        with self.assertRaises(ValueError):
            self.scores(data, histories)
        for h in histories:
            h["notes"]["procedure"] = None
        empty = self.scores({k: {} for k in data}, histories)
        self.assertIsNone(empty["primary"]["rate"])
        self.assertIsNone(empty["primary"]["test"])
        self.assertEqual(empty["withheld"], 432)
