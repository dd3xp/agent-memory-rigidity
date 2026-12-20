"""Competing notes disagree on opposite sides of a common objective."""
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.competing_check import scripted
from rigidity_benchmark.competing_design import CYCLE, VIEWS, allowed_slots, assignments, bounded_sender, lessons, plan
from rigidity_benchmark.diversity_design import aliases
from rigidity_benchmark.competing_score import contrast, randomization, summarize
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.competing_trial import Masks, execute
from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.diversity_syntax import order_request
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_tools import FINAL


class TestCompetingNotes(TestCase):
    def test_balanced_blocks_and_shared_present(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), 208)
        self.assertCountEqual([x for e in CYCLE for x in e], list(range(4))*2)
        self.assertEqual(len({s for h in lessons() for s in h.seeds}), 32)
        ranks, writers, matched, cells = [], Counter(), set(), Counter()
        for group in p["schedule"]:
            a, b = group["edge"]
            self.assertIn(a ^ b, (1, 2))
            g = group["sequence"]
            self.assertEqual(len(g), 40)
            seen = Counter()
            for i in range(0, 40, 5):
                scene = g[i:i+5]
                self.assertCountEqual([s["arm"] for s in scene], VIEWS)
                self.assertCountEqual([s["note_owner"] for s in scene], [None, *group["sources"]])
                self.assertEqual(len({(s["target"], s["width"], s["reference"], s["window"]) for s in scene}), 1)
                for s in scene:
                    target = s["target"]
                    self.assertEqual(s["reference"], target ^ 2)
                    self.assertEqual(s["source_order"], assignments(target)[s["arm"]])
                    if s["arm"] != "none":
                        owner = s["note_owner"]
                        writers[owner] += 1
                        if s["arm"] == "matched":
                            matched.add(owner)
                        self.assertEqual(lessons()[owner-1].orders, PAIRS[s["source_order"]])
                    seen[target, s["width"]] += 1
                    cells[target, s["width"], s["arm"]] += 1
            self.assertEqual(seen, {(j, w): 5 for j in (a, b) for w in range(1, 5)})
            menu = sites(group["menu_seed"], 4, 0)
            ranks.append(sorted(menu).index(next(k for k, v in menu.items() if v[0] == METHODS[0])))
            prev = Counter(aliases(s+37, 1)[METHODS[0]] for k in group["sources"] for s in lessons()[k-1].seeds)
            self.assertTrue(set(menu).isdisjoint(prev))
            self.assertEqual(sorted(prev.values()), [2]*4)
        self.assertCountEqual(ranks, range(4))
        self.assertEqual(writers, {k: 8 for k in range(1, 17)})
        self.assertEqual(len(matched), 8)
        self.assertEqual(sorted(cells.values()), [2]*80)
        for field in ("note_owner", "source_order", "target", "reference", "arm", "slot", "width", "rotation"):
            edited = deepcopy(p)
            edited["schedule"][0]["sequence"][0][field] = -1
            with self.assertRaises(ValueError):
                allowed_slots(edited)

    def test_absolute_identity(self):
        for i in range(4):
            a = assignments(i)
            for side in ("east", "west", "both"):
                self.assertEqual(edit_mask(PAIRS[i], PAIRS[a[side]]), side)
            options = [None, *range(4)]
            counts = Counter(contrast(i, x, y) for x, y in product(options, repeat=2))
            self.assertEqual(counts, {-2: 1, -1: 6, 0: 11, 1: 6, 2: 1})
            self.assertTrue(all(contrast(i, k, k) == 0 for k in options))
            self.assertEqual(contrast(i, a["east"], a["west"]), 2)
            self.assertEqual(contrast(i, a["west"], None), -1)
            self.assertEqual(contrast(i, None, a["west"]), 1)

    def test_crossed_exposures_and_no_duplicate_baseline(self):
        p = plan()
        def respond(req):
            if int(req.slot[-4:]) > 48:
                self.assertEqual(req.content["historical_facts"], [])
                self.assertNotIn("note_owner", req.content)
                self.assertNotIn("arm", req.content)
            return scripted(req)
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), p, respond, workers=4)
        self.assertEqual(len(calls), 208)
        result = summarize(p, report)
        self.assertEqual(result["registered"]["net"], 64)
        self.assertTrue(all(r["none"]["delivered"] and r["matched"]["delivered"]
                            and all(r[k]["follows"] and r[k]["product"] == k for k in ("east", "west", "both"))
                            for r in result["scenes"]))
        index = next(i for i, row in enumerate(report["rows"]) if row["arm"] == "none")
        for k in ("delete", "repeat", "source", "product"):
            edited = deepcopy(report)
            if k == "delete":
                del edited["rows"][index]
            elif k == "repeat":
                edited["rows"].append(edited["rows"][index])
            elif k == "source":
                edited["rows"][index]["note_owner"] = 1
            else:
                edited["rows"][index]["outcome"]["submitted"] = "neither"
            with self.assertRaises(ValueError):
                summarize(p, edited)

    def test_wrong_note_and_fact_leak(self):
        g = plan()["schedule"][0]
        item = next(i for i in g["sequence"] if i["arm"] == "west")
        notes = dict.fromkeys(g["sources"], "expected")
        for text, facts in [("unexpected", []), ("expected", ["should be empty"])]:
            data = dict(operation=FINAL, state=dict(actions_left=19), rules=dict(final=""),
                        saved_experience=text, historical_facts=facts)
            with self.assertRaisesRegex(ValueError, "Leaked facts"):
                Masks().add(g, item, order_request(item["slot"], data), notes)

    def test_ineligible_block_no_replacements(self):
        failed = fixture(("wrong", "wrong", "record"))
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), failed, workers=3)
        self.assertEqual(len(calls), 48)
        self.assertEqual(report["rows"], [])
        self.assertIsNone(summarize(plan(), report)["registered"]["two_sided_p"])

    def test_ineligible_source_loses_only_its_block(self):
        failed = fixture(("wrong", "wrong", "record"))
        def mixed(req):
            return failed(req) if int(req.slot[-4:]) <= 3 else scripted(req)
        with TemporaryDirectory() as td:
            report, calls = execute(Path(td), plan(), mixed, workers=2)
        self.assertEqual(len(calls), 48+3*40)
        self.assertEqual(summarize(plan(), report)["registered"]["n"], 24)
        self.assertEqual(report["enrollment"]["blocks"], list(range(2, 5)))
        self.assertEqual(report["enrollment"]["counts"]["eligible_sources"], 15)

    def test_positive_negative_and_concordant(self):
        self.assertTrue(randomization([2]*6+[0]*26)["supports_following"])
        self.assertTrue(randomization([-2]*6+[0]*26)["supports_reverse"])
        self.assertFalse(randomization([2]*5)["supports_following"])
        self.assertEqual(randomization([0]*32)["two_sided_p"], 1)
        self.assertIsNone(randomization([])["rate"])
        self.assertEqual(randomization([1, -2, 0, 0])["rate"], -1/8)
        for x in (True, 0.1, 3, None):
            with self.assertRaises(ValueError):
                randomization([x])

    def test_conditional_swap_matches_exhaustive(self):
        for values in product(range(-2, 3), repeat=4):
            nets = [sum(a*b for a, b in zip(values, signs)) for signs in product((-1, 1), repeat=4)]
            self.assertEqual(randomization(values)["two_sided_p"],
                             sum(abs(x) >= abs(sum(values)) for x in nets)/len(nets))

    def test_physical_cap(self):
        sender = bounded_sender(lambda *args: 1)
        body = canonical(dict(generationConfig=dict(maxOutputTokens=8192)))
        for _ in range(224):
            self.assertEqual(sender(None, body, None, "google"), 1)
        with self.assertRaises(RuntimeError):
            sender(None, body, None, "google")
        with self.assertRaises(ValueError):
            sender(None, body, None, "responses")
