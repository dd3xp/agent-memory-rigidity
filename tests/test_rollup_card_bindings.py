"""All requests are serialized in memory. No reader, live draw, sender or model."""

from copy import deepcopy
from itertools import product
import json
from random import Random
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark import openness47_design as env
from rigidity_benchmark import rollup_binding_effects as effects
from rigidity_benchmark import rollup_card_bindings as controls
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.price44_request import ORDERS, execute_plan
from rigidity_benchmark.rollup_matched_practice import cycles
from rigidity_benchmark.rollup_workflow_tag import amount_pairs
from tests.test_rollup_workflow_tag import body, sample


def examples():
    """Distinct from the 32 v64 amount sets. Never an experimental allocation."""
    rng = Random("SYNTHETIC-CARD-CHECK-ONLY")
    prior = replica()["schedule"]
    seen = {tuple(sorted(v)) for g in prior for v in (g["amounts"], *g["old"])}
    fresh = rng.sample(list(amount_pairs(prior)), 32)
    groups = []
    for i, amounts in enumerate(fresh, 1):
        other = rng.sample("BCDEFG", 6)
        names = "".join(other[:4] + ["A"] + other[4:])
        a, b = env.old_jobs(rng)
        for v in (amounts, a, b):
            key = tuple(sorted(v))
            if key in seen:
                raise ValueError("Unexpected repeated synthetic example")
            seen.add(key)
        groups.append(dict(owner=i, names=names, view="".join(rng.sample(env.NAMES, 7)),
                           amounts=amounts, volumes=env.volumes(rng), old=[a, b],
                           jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)]))
    return groups


def synthetic(group):
    history = sample(group)
    args = history["notes"]["awm_rule"]["workflows"][0]["actions"][0]["args"]
    history["notes"]["procedure"] = "A test.\n" + "\n".join(f"{k} -> {v}" for k, v in args.items())
    return history


class Cards(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = examples()

    def test_pair_constraints_and_number_of_edits(self):
        found = controls.layouts()
        self.assertEqual(len(set(found)), 4)
        for left, right in found:
            self.assertEqual(cycles(left), (1, 3, 3))
            self.assertEqual(cycles(right), (1, 6))
            self.assertEqual(cycles(tuple(right[left.index(i)] for i in range(7))), (1, 2, 2, 2))
            for i in range(7):
                self.assertEqual(left[i] < 5, right[i] < 5)
                self.assertEqual(left.index(i) < 5, right.index(i) < 5)
                self.assertEqual(len({i, left[i], right[i]}), 1 if i == 4 else 3)

    def test_actions_and_bytes_under_both_prices_and_every_map(self):
        checked = 0
        for group in self.groups:
            env.qualify_geometry(group)
            history = synthetic(group)
            initial = canonical([group, history])
            for price, pair in product((False, True), controls.layouts()):
                packets, edits = controls.diagnostic(group, history, price, pair)
                self.assertEqual(edits, dict(procedure=6, awm_rule=12))
                base = set()
                for arm, cells in packets.items():
                    self.assertEqual(len({len(raw) for raw in cells.values()}), 1)
                    self.assertEqual(len(cells), 4)
                    for (alphabet, direction), raw in cells.items():
                        card = body(raw)
                        text = card.pop("saved_experience")
                        base.add(canonical(card))
                        self.assertEqual(card["job"], env.task(group, item=dict(width=2, changed=price)))
                        for j, facts in enumerate(card["historical_facts"]):
                            job = env.task(group, old=j)
                            for row in job["streams"]:
                                del row["stream"]
                            self.assertEqual(facts["job"], job)
                        if arm == "procedure":
                            self.assertTrue(text.startswith("A test.\n"))
                            args = dict(s.split(" -> ") for s in text.splitlines()[1:])
                        else:
                            demo, = json.loads(text)["workflows"]
                            args = demo["actions"][0]["args"]
                            rows = demo["observation"]["streams"]
                            self.assertEqual({r["stream"] for r in rows}, set(args))
                            charged = sum(r["prices"][args[r["stream"]]] for r in rows)
                            self.assertEqual(charged, demo["outcome"]["cost"])
                            for key, goal in (("amount", "target"), ("volume", "center")):
                                total = sum(r[key] for r in rows if args[r["stream"]] == ORDERS[1])
                                self.assertLessEqual(abs(total - demo["observation"][goal]),
                                                     int(key == "volume"))
                        # Independent rank decoder, including the six non-overlapping tags.
                        self.assertEqual("".join(sorted(args)), controls.ALPHABETS[alphabet])
                        bits = "".join(str(ORDERS.index(args[k])) for k in sorted(args))
                        old = history["old"][0]["plan"]
                        self.assertEqual(sum(a != b for a, b in zip(bits, old, strict=True)),
                                         0 if direction == "keep" else 6)
                        result = execute_plan(card["job"], bits, "submitted")
                        self.assertTrue(result["delivered"])
                        self.assertEqual(result["cost"], 34 if price == (direction == "keep") else 22)
                        checked += 1
                self.assertEqual(len(base), 1)
                self.assertEqual(canonical([group, history]), initial)
        self.assertEqual(checked, 2048)

    def test_explicit_tokens_only_and_non_manipulable_material(self):
        group = self.groups[0]
        history = synthetic(group)
        text = 'A test "B" C D E F G. GG D_1 f C5 é文'
        history["notes"]["procedure"] = text
        packet, edits = controls.diagnostic(group, history, True, controls.layouts()[0])
        self.assertEqual(edits["procedure"], 6)
        for raw in packet["procedure"].values():
            self.assertTrue(body(raw)["saved_experience"].endswith(" GG D_1 f C5 é文"))
        history["notes"]["procedure"] = "B"
        _, edits = controls.diagnostic(group, history, False, controls.layouts()[0])
        self.assertEqual(edits["procedure"], 1)
        history["notes"]["procedure"] = "A test. GG D_1 f C5"
        packet, edits = controls.diagnostic(group, history, True, controls.layouts()[0])
        self.assertEqual((packet["procedure"], edits["procedure"]), ({}, 0))
        self.assertEqual(len(packet["awm_rule"]), 4)

    def test_mismatched_or_unavailable_source_is_not_rewritten(self):
        group = self.groups[0]
        history = synthetic(group)
        invalid = deepcopy(history)
        invalid["notes"]["awm_rule"]["workflows"][0]["outcome"]["cost"] += 1
        pair = controls.layouts()[0]
        for item in (invalid, dict(history, owner=-1),
                     dict(history, notes=dict(history["notes"], procedure=None))):
            with self.assertRaises(ValueError):
                controls.diagnostic(group, item, True, pair)
        with self.assertRaises(ValueError):
            controls.diagnostic(group, history, False, (pair[1], pair[0]))

    def test_wire_rejects_a_second_change_or_an_unmarked_position(self):
        pristine, edit = 'A test "B".', 'A test "H".'
        left = controls._wire({"operation": "publish_rollup", "field": "other"}, pristine)
        right = controls._wire({"operation": "publish_rollup", "field": "other"}, edit)
        self.assertEqual(controls._wire_match(left, right, pristine, edit), 1)
        for changed in (right.replace(b"other", b"OTHER"), right + b" "):
            with self.assertRaises(ValueError):
                controls._wire_match(left, changed, pristine, edit)
        text = edit.replace("test", "case")
        with self.assertRaises(ValueError):
            controls._wire_match(left, controls._wire({"operation": "publish_rollup", "field": "other"}, text), pristine, text)

    def test_upstream_change_only_edits_assignment(self):
        for group in self.groups:
            history = synthetic(group)
            args = history["notes"]["awm_rule"]["workflows"][0]["actions"][0]["args"]
            receipts = [dict(job=env.task(group, old=j), choices=args, accepted=True,
                             submitted=True, charges=r["charges"], cost=r["cost"])
                        for j, r in enumerate(history["old"])]
            first, second = controls.writer_control(receipts)
            self.assertEqual(len(first) - len(second), 22)
            original, revised = body(first), body(second)
            self.assertEqual(original.pop("assignment").replace(" with these stream IDs", ""),
                             revised.pop("assignment"))
            self.assertEqual(original, revised)


class Identification(TestCase):
    def test_four_explanations_and_a_false_positive(self):
        expected = {"price": (0, 0, 0), "literal": (2, 0, 2), "rank": (0, 0, 0),
                    "both_literal": (2, 2, 0), "demo_opposite": (0, -2, 2)}
        for policy, target in expected.items():
            result = effects.contrast(effects.witness(policy))
            own, demo = (result["arms"][k] for k in controls.CARDS)
            self.assertEqual((own["score"], demo["score"], result["differential"]["score"]), target)
            by_alphabet = own["by_alphabet"]
            projected = tuple(by_alphabet[a]["score"] for a in ("overlap", "separate"))
            self.assertEqual(projected, {"rank": (2, 2), "both_literal": (2, 0),
                                         "literal": (2, 0)}.get(policy, (0, 0)))
            if policy in ("literal", "rank"):
                data = own["by_alphabet"]["overlap"]["by_price"]
                self.assertEqual([data[t]["bill_keep_minus_reverse"] for t in effects.PRICES],
                                 [-12, 12])

    def test_one_price_exhaustive_missing_bounds(self):
        keys = [c for c in effects.CELLS if c[0] == "changed"]
        base = effects.witness("price")
        self.assertEqual(len(keys), 8)
        # Compute the joint feasible range independently, by collapsing all
        # 2^8 complete panels into each matching incomplete pattern.
        bounds = {}
        for bits in product("AB", repeat=8):
            signs = (1, -1, -1, 1, -1, 1, 1, -1)
            score = sum(sign for sign, bit in zip(signs, bits, strict=True) if bit == "A")
            for mask in product((False, True), repeat=8):
                row = tuple("rejected" if gap else bit for gap, bit in zip(mask, bits, strict=True))
                lo, hi = bounds.get(row, (score, score))
                bounds[row] = min(lo, score), max(hi, score)
        self.assertEqual(len(bounds), 6561)
        for row, endpoints in bounds.items():
            result = effects.contrast(base | dict(zip(keys, row, strict=True)))
            obs = result["differential"]
            self.assertEqual(obs["bounds"], endpoints)
            self.assertEqual(obs["score"] is None, "rejected" in row)

    def test_all_missing_reasons_distinct_and_no_credit(self):
        panel = effects.witness("literal")
        firsts = [c for c in effects.CELLS if c[1] == "procedure" and c[3] == "keep"]
        for cell, gap in zip(firsts, effects.GAPS, strict=True):
            panel[cell] = gap
        result = effects.contrast(panel)
        self.assertEqual(result["gaps"], dict.fromkeys(effects.GAPS, 1))
        self.assertIsNone(result["differential"]["score"])
        self.assertEqual(result["arms"]["awm_rule"]["score"], 0)
        for pair in result["arms"]["procedure"]["by_alphabet"].values():
            for cell in pair["by_price"].values():
                self.assertIsNone(cell["bill_keep_minus_reverse"])
        with self.assertRaises(ValueError):
            effects.contrast({})
        with self.assertRaises(ValueError):
            effects.contrast(dict(panel, unexpected="A"))
