"""Crossed notes have one shared baseline and a common product identity per task."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical
from rigidity_benchmark.crossed_check import scripted
from rigidity_benchmark.crossed_design import BLOCKS, VIEWS, allowed_slots, bounded_sender, lessons, plan
from rigidity_benchmark.crossed_history_control import outcome_controls
from rigidity_benchmark.crossed_score import randomization, summarize
from rigidity_benchmark.crossed_sensitivity import convolve, enumerate_tails, exact
from rigidity_benchmark.crossed_trial import Masks, execute
from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.diversity_syntax import order_request
from rigidity_benchmark.selective_graph import METHODS
from rigidity_benchmark.split_learning_control import fixture
from rigidity_benchmark.split_tools import FINAL


class TestCrossedNotes(TestCase):
    def test_balanced_blocks_and_shared_present(self):
        p = plan()
        self.assertEqual(len(allowed_slots(p)), 240)
        self.assertCountEqual([x for e in BLOCKS for x in e], list(range(4))*4)
        self.assertEqual(len({s for h in lessons() for s in h.seeds}), 32)
        ranks = []
        for group in p["schedule"]:
            a, b = group["edge"]
            self.assertIn(a ^ b, (1, 2))
            g = group["sequence"]
            self.assertEqual(len(g), 24)
            seen = Counter()
            for i in range(0, 24, 3):
                scene = g[i:i+3]
                self.assertCountEqual([s["arm"] for s in scene], VIEWS)
                self.assertCountEqual([s["note_owner"] for s in scene], [None, *group["sources"]])
                self.assertEqual(len({(s["target"], s["width"], s["stale"], s["window"]) for s in scene}), 1)
                for s in scene:
                    self.assertEqual({s["target"], s["stale"]}, {a, b})
                    if s["arm"] != "none":
                        self.assertEqual(s["note_owner"], group["sources"][
                            group["edge"].index(s["target" if s["arm"] == "matched" else "stale"])])
                    seen[s["target"], s["width"]] += 1
            self.assertEqual(seen, {(j, w): 3 for j in (a, b) for w in range(1, 5)})
            menu = sites(group["menu_seed"], 4, 0)
            ranks.append(sorted(menu).index(next(k for k, v in menu.items() if v[0] == METHODS[0])))
        self.assertCountEqual(ranks, list(range(4))*2)
        for field in ("note_owner", "target", "stale", "arm", "slot", "width", "rotation"):
            edited = deepcopy(p)
            edited["schedule"][0]["sequence"][0][field] = -1
            with self.assertRaises(ValueError):
                allowed_slots(edited)

    def test_same_product_control(self):
        controls = outcome_controls([dict(matched_order=i["target"], stale_order=i["stale"])
                                     for g in plan()["schedule"] for i in g["sequence"][::3]])
        self.assertEqual(controls["ignoring_source"], 625)
        self.assertEqual(controls["common_reference_nonzero"], 0)
        self.assertEqual(controls["constants"], [[0, 16]]*4)
        self.assertEqual(controls["copy_source"], [64, 64])
        self.assertEqual(controls["no_product"], [0, 0])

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
        self.assertEqual(len(calls), 240)
        result = summarize(p, report)
        self.assertEqual(result["registered"]["stale_only"], 64)
        self.assertTrue(all(r["none"]["delivered"] and r["matched"]["delivered"]
                            and not r["stale"]["delivered"] for r in result["scenes"]))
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
        item = next(i for i in g["sequence"] if i["arm"] == "stale")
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
        self.assertEqual(len(calls), 48+7*24)
        self.assertEqual(summarize(plan(), report)["registered"]["n"], 56)
        self.assertEqual(report["enrollment"]["blocks"], list(range(2, 9)))
        self.assertEqual(report["enrollment"]["counts"]["eligible_sources"], 15)

    def test_positive_negative_and_concordant(self):
        def pair(a, b):
            return dict(stale=dict(obsolete=a), matched=dict(obsolete=b))
        x, y = pair(True, False), pair(False, True)
        result = randomization([x]*10+[y]*2+[pair(True, True)]*4+[pair(False, False)]*2)
        self.assertEqual(result["two_sided_p"], 158/4096)
        self.assertTrue(result["supports_increase"])
        self.assertTrue(randomization([y]*7)["supports_decrease"])
        self.assertFalse(randomization([x]*5)["supports_increase"])
        self.assertEqual(randomization([pair(True, True)])["net"], 0)

    def test_illustrative_design_math(self):
        self.assertEqual(exact(12, 10), Fraction(158, 4096))
        for n in (8, 32, 64):
            a, b = Fraction(3, 8), Fraction(3, 4)
            self.assertEqual(enumerate_tails(n, a, b), convolve(n, a, b))

    def test_physical_cap(self):
        sender = bounded_sender(lambda *args: 1)
        body = canonical(dict(generationConfig=dict(maxOutputTokens=8192)))
        for _ in range(256):
            self.assertEqual(sender(None, body, None, "google"), 1)
        with self.assertRaises(RuntimeError):
            sender(None, body, None, "google")
        with self.assertRaises(ValueError):
            sender(None, body, None, "responses")
