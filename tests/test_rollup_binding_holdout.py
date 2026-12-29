"""Check a synthetic holdout using the published learning and decision formats."""

from collections import Counter, defaultdict
from copy import deepcopy
from itertools import groupby, permutations
import json
from unittest import TestCase
from unittest.mock import patch

from research.build_reuse import canonical
from rigidity_benchmark import awm64_trial, rollup_binding_holdout as hold
from rigidity_benchmark.price44_request import execute_plan
from tests.test_rollup_card_bindings import synthetic
from tests.test_rollup_workflow_tag import body


def example(group):
    history = synthetic(group)
    demo, = history["notes"]["awm_rule"]["workflows"]
    demo["observation"] = hold.env.task(group, old=group["pick"])
    return history


def profiles(groups):
    for group in groups:
        a, b, c, d, e, f, g = group["volumes"][1]
        yield min((u, v, e, f, g) for u in ((a, b), (b, a)) for v in ((c, d), (d, c)))


class IndependentPanel(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed = "a" * 64
        cls.plan = hold.candidate(cls.seed, synthetic=True)
        cls.groups = cls.plan["groups"]
        cls.history = [example(g) for g in cls.groups]

    def freeze(self, histories):
        return hold.materialize(self.plan, self.seed, histories, synthetic=True)

    def test_holdout_and_original_have_no_reused_jobs(self):
        prior = hold.replica()["schedule"]

        def amounts(groups):
            return {tuple(sorted(v)) for g in groups for v in (g["amounts"], *g["old"])}

        def targets(groups):
            return {hold.env.task(g, item=dict(width=2, changed=True))["target"] for g in groups}

        for keys, count in ((amounts, 72), (targets, 24), (lambda gs: set(profiles(gs)), 24)):
            self.assertEqual(len(keys(self.groups)), count)
            self.assertTrue(keys(self.groups).isdisjoint(keys(prior)))
        alternative = hold.candidate("b" * 64, synthetic=True)
        self.assertNotEqual(self.plan["groups"], alternative["groups"])
        self.assertNotEqual(self.plan["sequence"], alternative["sequence"])

    def test_roles_and_first_order_block_balance(self):
        visits = defaultdict(list)
        for i in range(4):
            people = [g for g in self.groups if g["layout"] == i]
            self.assertEqual(len(people), 6)
            self.assertEqual(sum(g["pick"] for g in people), 3)
            for j, labels in enumerate(zip(*(g["names"] for g in people), strict=True)):
                self.assertEqual(sorted(labels), list("AAAAAA" if j == 4 else "BCDEFG"))
            pairs = Counter()
            for g in people:
                series = list(map(tuple, g["visits"]))
                self.assertCountEqual(series, hold.BLOCKS)
                pairs.update(zip(series, series[1:]))
                for index, block in enumerate(series):
                    visits[i, index].append(block)
            self.assertEqual(pairs, Counter(permutations(hold.BLOCKS, 2)))
        self.assertEqual(len(visits), 24)
        for blocks in visits.values():
            self.assertCountEqual(blocks, hold.BLOCKS)

    def test_all_slots_and_within_block_orders(self):
        seq = self.plan["sequence"]
        slots = [s for g in self.groups for s in (*g["practice"], g["writing"]["procedure"])]
        self.assertEqual(slots + [r["slot"] for r in seq],
                         [f"formal-{i:04}" for i in range(1, 601)])
        orders = defaultdict(list)
        visit = Counter()

        def key(r):
            price, arm, alphabet, _ = r["cell"]
            return r["owner"], price, "natural" if alphabet == "natural" else arm

        for i, ((k, price, arm), records) in enumerate(groupby(seq, key)):
            self.assertEqual(visit[k], i // 24)
            self.assertEqual(self.groups[k - 1]["visits"][visit[k]], [price, arm])
            visit[k] += 1
            cells = [r["cell"] for r in records]
            orders[price, arm].append(tuple(c[1] if arm == "natural" else tuple(c[2:]) for c in cells))
        self.assertEqual(visit, Counter({k: 6 for k in range(1, 25)}))
        for block in hold.BLOCKS:
            expected = (list(permutations(hold.MATERIALS)) * 4 if block[1] == "natural"
                        else permutations(hold.VARIANTS))
            self.assertCountEqual(orders[block], expected)

    def test_learning_uses_two_real_receipt_positions_and_one_note(self):
        group = self.groups[0]
        packets = []

        def intercept(adapter, req, audit):
            packets.append(req)
            if req.memory:
                return {"workflow": "B and C."}
            bits = hold.env.display(hold.env.A, group["names"])
            return execute_plan(req.content["job"], bits, "submitted")

        with patch.object(awm64_trial, "decide", intercept), patch.object(awm64_trial, "ask", intercept):
            history = awm64_trial.learn(group, hold.MODEL, None, [])
        self.assertEqual([r.slot for r in packets], ["formal-0001", "formal-0002", "formal-0003"])
        first, second, save = [body(r.wire_bytes()) for r in packets]
        self.assertNotIn("previous_receipt", first)
        self.assertEqual(second["previous_receipt"], save["completed_jobs"][0])
        self.assertEqual([e["job"] for e in save["completed_jobs"]], [first["job"], second["job"]])
        self.assertEqual(history["notes"]["awm_rule"], self.history[0]["notes"]["awm_rule"])
        self.assertEqual(hold.availability(group, history)["edits"], 2)

    def test_natural_arms_match_original_and_edited_arms_only_differ_in_card(self):
        before = canonical(self.history)
        status, jobs, withheld = self.freeze(self.history)
        self.assertEqual((len(status), len(jobs), withheld), (24, 528, []))
        self.assertEqual(len({r.wire_bytes() for r, _, _ in jobs}), 528)
        bases = defaultdict(set)
        for req, k, (price, arm, alphabet, direction) in jobs:
            item = dict(slot=req.slot, arm=arm, width=2, changed=price == "changed")
            original = hold.heldout(self.groups[k - 1], self.history[k - 1], item, hold.MODEL)[0]
            data = body(req.wire_bytes())
            if alphabet == "natural":
                self.assertEqual(direction, "original")
                self.assertEqual(req.wire_bytes(), original.wire_bytes())
                self.assertEqual("saved_experience" in data, arm != "facts")
                if arm == "awm_rule":
                    self.assertIsInstance(data["saved_experience"], dict)
                continue
            self.assertEqual(data["job"], original.content["job"])
            for ep in data["historical_facts"]:
                for row in ep["job"]["streams"]:
                    self.assertNotIn("stream", row)
            text = data.pop("saved_experience")
            self.assertIsInstance(text, str)
            if arm == "awm_rule":
                demo, = json.loads(text)["workflows"]
                self.assertEqual(set(demo), {"observation", "actions", "task", "outcome"})
            bases[k, price].add(canonical(data))
        self.assertEqual(len(bases), 48)
        self.assertTrue(all(len(values) == 1 for values in bases.values()))
        self.assertEqual(canonical(self.history), before)

    def test_eligibility_is_decided_without_a_heldout_answer(self):
        items = deepcopy(self.history)
        for i, note in enumerate((None, "A general note.", "B and H", "B and C", "B")):
            items[i]["notes"]["procedure"] = note
        items[3]["notes"]["awm_rule"] = None
        items[3]["old"] = [execute_plan(hold.env.task(self.groups[3], old=i), "0000000", "submitted")
                           for i in range(2)]
        status, jobs, withheld = self.freeze(items)
        self.assertEqual(Counter(p["owner"] for p in withheld), {1: 18, 2: 16, 3: 16, 4: 18})
        self.assertEqual((status[2]["edits"], status[3]["alias_occurrences"],
                          status[4]["successes"], status[5]["distinct"]), (0, 1, 0, 1))
        self.assertEqual([k for k, info in status.items() if not info["comparable"]], [1, 2, 3, 4])
        self.assertEqual(sum(c[1] == "facts" for _, _, c in jobs), 48)
        self.assertEqual([r.slot for r, _, _ in jobs],
                         [p["slot"] for p in self.plan["sequence"] if p not in withheld])

    def test_only_success_overrides_the_preselected_index(self):
        group = self.groups[0]
        i, j = group["pick"], 1 - group["pick"]
        sample = deepcopy(self.history[0])
        sample["old"][i] = execute_plan(hold.env.task(group, old=i), None, "invalid")
        with self.assertRaises(ValueError):
            hold.availability(group, sample)
        demo, = sample["notes"]["awm_rule"]["workflows"]
        demo["observation"] = hold.env.task(group, old=j)
        self.assertEqual(hold.availability(group, sample)["successes"], 1)
        self.assertTrue(hold.availability(group, sample)["comparable"])

    def test_wrong_order_inconsistent_claims_and_mismatched_practice_fail(self):
        with self.assertRaises(ValueError):
            hold.validate(dict(self.plan, synthetic=False), self.seed, synthetic=True)
        order = deepcopy(self.plan)
        order["sequence"].reverse()
        with self.assertRaises(ValueError):
            hold.validate(order, self.seed, synthetic=True)
        group = self.groups[0]
        for issue in ("choice", "cost", "note", "index", "other"):
            sample = deepcopy(self.history[0])
            if issue == "choice":
                demo, = sample["notes"]["awm_rule"]["workflows"]
                demo["observation"] = hold.env.task(group, old=1 - group["pick"])
            elif issue == "cost":
                sample["old"][0]["cost"] += 1
            elif issue == "note":
                sample["notes"]["procedure"] = ""
            elif issue == "index":
                sample["owner"] = True
            else:
                sample["notes"]["awm_lm"] = "unexpected"
            with self.assertRaises(ValueError):
                hold.availability(group, sample)
