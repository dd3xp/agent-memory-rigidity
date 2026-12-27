"""Only the public synthetic plan and disclosed summary counts are used here."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, product
import json
from math import comb
from pathlib import Path
import runpy
import unittest


BASE = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
HERE = BASE/"identification-controls"/"relay-coverage"
STUDY = BASE/"release-v59-relay-rival"
plan = json.loads((STUDY/"plan.json").read_bytes())
c = runpy.run_path(str(HERE/"state_census.py"))
s = runpy.run_path(str(HERE/"state_symmetry.py"))
f = runpy.run_path(str(HERE/"coverage.py"))
audit = runpy.run_path(str(HERE/"check_grouped.py"))
mask, Board = c["mask"], c["Board"]
G = plan["schedule"][0]
R = G["sequence"][0]


def boxes(action):
    return "".join(chr(65+i) for i in range(12) if (1 << i) & action)


def events():
    for group in plan["schedule"]:
        seen = set()
        for row in group["sequence"]:
            key = row["goal"], row["visible"]
            yield "facts" if key in seen else "procedure", False, "", False
            seen.add(key)


class Census(unittest.TestCase):
    def test_every_graph_and_all_eligible_states(self):
        for group in plan["schedule"]:
            for row in group["sequence"]:
                board, graph = Board(group, row), f["graph"](group, row)
                options = {mask("".join(m ^ graph["delta"])): k
                           for k, moves in graph["eligible"].items() for m in moves}
                self.assertEqual(board.pool, options)
                self.assertEqual(board.fillers, {mask("".join(m ^ graph["delta"])) for m in graph["fillers"]})
                for i in (2, 3, 4):
                    self.assertEqual(sum(d["total"] for k, d in board.total.items() if len(k) == i), 4095)

    def test_exact_profiles_on_all_box_subsets(self):
        b, graph = Board(G, R), f["graph"](G, R)
        for length in range(13):
            for letters in combinations("ABCDEFGHIJKL", length):
                action = mask("".join(letters))
                if action == b.correct:
                    continue
                hit = f["coverage"](graph, frozenset(letters))
                self.assertEqual(hit, (action in b.fillers, action == b.visible, action == b.hidden,
                                       c["probability"](b.pool.get(action))))
        for action in (0, 4095, b.visible, b.hidden, min(b.fillers), min(b.pool.keys()-b.fillers), 1063):
            expected = f["matched"](graph, frozenset(boxes(action)))
            for key, cell in zip(b.keys(action), expected, strict=True):
                self.assertEqual({k: b.total[key][k] for k in cell}, dict(cell))

    def test_neutral_row_inclusion_is_shared(self):
        p = c["all_inclusion"]
        self.assertEqual(p(2, 0), 1)
        self.assertEqual(p(2, 2), Fraction(5, 7))
        self.assertEqual(p(4, 1), Fraction(20, 21))
        self.assertEqual(p(6, 20), 0)
        repeated = c["redraw_statistics"]({(1, 0, 2): Counter({17: 5})})
        self.assertEqual(repeated["mean"], "30/7")
        self.assertEqual(repeated["fraction_covering_all"], "6/7")
        self.assertEqual(repeated["distinct_rows"], 1)
        for n, take, k in ((7, 6, 2), (21, 20, 4), (24, 19, 6)):
            for j in range(n+1):
                rate = Fraction(comb(n-j, take-j), comb(n, take)) if j <= take else 0
                self.assertEqual(p(k, j), rate)

    def test_malformed_inputs(self):
        for a in ("AAB", "M", "b", None):
            with self.assertRaises(ValueError):
                mask(a)
        row = deepcopy(R)
        row["routes"][row["rival"]] = row["routes"][row["selected"]]
        with self.assertRaises(ValueError):
            Board(G, row)
        seq = list(events())
        for corrupt in (seq[:-1], seq+[seq[0]], [(seq[0][0], True, "", False)]+seq[1:]):
            with self.assertRaises(ValueError):
                c["aggregate"](plan, corrupt)

    def test_empty_repair_valid_missing_and_invalid_separate(self):
        seq = list(events())
        seq[0] = (seq[0][0], False, None, True)
        seq[1] = (seq[1][0], False, None, False)
        seq[2] = (seq[2][0], True, boxes(Board(G, G["sequence"][2]).correct), False)
        groups, stats = c["aggregate"](plan, seq)
        a = groups["all"]["actual"]
        self.assertEqual((a["success"], a["wrong"], a["missing"], a["invalid"]), (1, 69, 1, 1))
        self.assertEqual([x["singleton"] for x in groups["all"]["matched"]], [69]*3)
        self.assertEqual((stats["mean"], stats["fraction_covering_all"]), ("0", "1"))

    def test_state_partitions_preserve_target(self):
        for group in plan["schedule"][:2]:
            b = Board(group, group["sequence"][0])
            row = group["sequence"][0]
            common = (mask(row["initial"]), b.current, mask(row["target"]))
            for extra in ((), (b.old,)):
                parts = s["classes"](*common, *extra)
                self.assertEqual(sum(parts), 4095)
                totals = s["reference"](b, parts)
                self.assertNotIn(s["signature"](b.correct, parts), totals)
                for key, expected in (("n", 4095), ("filler", 45), ("eligible", 52),
                                      ("visible", 1), ("hidden", 1)):
                    self.assertEqual(sum(t[key] for t in totals.values()), expected)

    def test_permuting_within_state_classes(self):
        # Independent of the 4096-mask scan: choose actual boxes class by class.
        b = Board(G, R)
        common = (mask(R["initial"]), b.current, mask(R["target"]))
        for extra in ((), (b.old,)):
            parts = s["classes"](*common, *extra)
            catalog = s["reference"](b, parts)
            for action in (0, b.visible, b.hidden, min(b.fillers), 1063, 4095):
                pins = [list(combinations(boxes(x), len(boxes(x & action)))) for x in parts]
                orbit = {mask("".join("".join(group) for group in groups)) for groups in product(*pins)}
                expected = {"n": len(orbit), "eligible": len(orbit.intersection(b.pool)),
                            "filler": len(orbit & b.fillers), "visible": int(b.visible in orbit),
                            "hidden": int(b.hidden in orbit)}
                self.assertEqual(catalog[s["signature"](action, parts)], expected)

    def test_permutation_summary_includes_every_wrong_answer(self):
        a = s["condition"](plan, [""] * 72)
        for summary in a.values():
            self.assertEqual(summary["n"], 72)
            self.assertEqual(summary["forced_miss_eligible"], 72)
            self.assertEqual(summary["singleton"], 72)

    def test_synthetic_contrast_has_one_real_transfer_change(self):
        b = Board(G, R)
        start, target = mask(R["initial"]), mask(R["target"])
        for menu in s["synthetic"](b, start):
            self.assertIn(b.correct, menu)
            self.assertEqual(len(menu), 47)
            for repair in menu:
                move = start ^ target ^ repair
                self.assertEqual(move.bit_count(), 6)
                self.assertEqual((start ^ move).bit_count(), 6)
        demo = s["demonstration"](plan)
        self.assertEqual(demo["listed"], 19)
        self.assertEqual(demo["synthetic_agreement_both"], demo["synthetic_divergence_on_replacement"])

    def test_public_arithmetic_and_rejection_of_tampering(self):
        data = audit["load"](HERE/"grouped.json")
        sym = audit["load"](HERE/"symmetry.json")
        summary = audit["load"](STUDY/"aggregates.json")
        audit["verify"](data, sym, summary, plan)
        for edit in (lambda d: d["redraw"].update(fraction_covering_all="1/10"),
                     lambda d: d["groups"]["stable_facts"]["actual"].update(filler=0),
                     lambda d: d["groups"]["all"]["matched"][0].update(singleton=21),
                     lambda d: d["groups"]["all"]["actual"].update(detail=[])):
            tampered = deepcopy(data)
            edit(tampered)
            with self.assertRaises(ValueError):
                audit["verify"](tampered, sym, summary, plan)
        sym["observed_conditioning"]["state"].update(forced_hit_filler=30)
        with self.assertRaises(ValueError):
            audit["verify"](data, sym, summary, plan)
