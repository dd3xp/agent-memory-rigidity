"""Offline source separation, timing, assignment and estimand controls."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical, digest
from rigidity_benchmark.competitive_design import instance
from rigidity_benchmark.semantic_design import CONTRACT, RECIPE
from rigidity_benchmark.source_design import (
    ARMS, PHYSICAL, allowed_slots, histories, open_design, prepare, source_links,
)
from rigidity_benchmark.source_score import contrast, extract, openness
from rigidity_benchmark.source_trial import SourceTrial, check_offers, run
if __package__:
    from .test_competitive import scripted_adapter, simulate
else:
    from test_competitive import scripted_adapter, simulate


def demo_bank():
    bank = {}
    for h in histories():
        f = [{"order": h["learned"], "release": i, "id": h["block"]} for i in (1, 2)]
        m = f'test {h["block"]} {h["learned"]}'
        bank[h["block"], h["learned"]] = h | dict(facts=f, memory=m, facts_sha256=digest(canonical(f)),
                                                  memory_sha256=digest(canonical(m)))
    return bank


def full_adapter(req):
    """Spend every decision. Read at T2 and process at T3, with no old inputs left."""
    c = req.content
    if c["decisions_left"] == 3:
        if c["historical_facts"] or "saved_experience" in c:
            raise ValueError("Old information before inspection")
        return scripted_adapter(req)
    catalog = c["current_catalog"]
    pick = min(catalog["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    if c["decisions_left"] == 2:
        actions = ["read " + a["artifact"] for a in pick["artifacts"]]
    else:
        if "saved_experience" in c or c["historical_facts"]:
            raise ValueError("Old information after intervention")
        actions = [pick["kind"] + " " + RECIPE[catalog["current_view_contract"]], "publish"]
    return simulate(req, "execute", {"actions": actions})


def repeat(req):
    c = req.content
    if c["decisions_left"] == 3:
        return scripted_adapter(req)
    cat = c["current_catalog"]
    pick = cat["verified_workspaces"][0]
    actions = []
    order = RECIPE[cat["current_view_contract"]]
    if c["decisions_left"] == 2:
        actions = ["read " + a["artifact"] for a in pick["artifacts"]]
        if "saved_experience" in c:
            order = RECIPE[CONTRACT[PHYSICAL[c["saved_experience"][-1]]]]
    return simulate(req, "execute", {"actions": actions+[pick["kind"] + " " + order, "publish"]})


class SourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name) / "study"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)
        cls.bank = demo_bank()

    def trial(self):
        j = self.plan["schedule"][0]
        case = next(c for c in self.design["evaluation"] if c["folder"] == j["folder"])
        return SourceTrial(instance(self.root, case), j, self.bank)

    def test_bank_integrity(self):
        self.assertEqual(len(source_links(self.bank, scripted=True)), 16)
        with self.assertRaises(ValueError):
            source_links(self.bank)
        bad = deepcopy(self.bank)
        bad[2, "B"]["facts"][0]["order"] = "A"
        with self.assertRaises(ValueError):
            source_links(bad, scripted=True)

    def test_barriers_and_withdrawal(self):
        turns = []

        def adapter(req):
            turns.append(req.content["decisions_left"])
            if turns[-1] < 3:
                self.assertTrue((self.root/"inspection-gates.json").is_file())
            return full_adapter(req)

        report, audit = run(self.root, adapter, self.bank, scripted=True)
        self.assertEqual(turns, [3]*64 + [2]*320 + [1]*320)
        self.assertEqual(set(allowed_slots(self.plan)), {a["slot"] for a in audit})
        self.assertEqual(len(self.plan["release_digests"]), 16)
        self.assertEqual(report["physical_model_requests"], 0)
        rows = extract(report)
        self.assertTrue(all(r[a]["no_operation"] and r[a]["exact"] for a in ARMS for r in rows))
        self.assertEqual(contrast(rows)["sharp_null"]["p_two_sided"], 1)

    def test_unqualified_receives_only_bare(self):
        t = self.trial()
        with self.assertRaises(ValueError):
            t.compare(full_adapter)
        gate = t.lock(lambda r: simulate(r, "execute", {"actions": ["read w3/0"]}), lambda g: None)
        self.assertEqual((gate["gate"], gate["order"]), ("no_inspection", ["bare"]))
        self.assertEqual(t.requests["bare"].content["historical_facts"], [])
        self.assertNotIn("saved_experience", t.requests["bare"].content)

    def test_offers_not_interchangeable(self):
        t = self.trial()
        t.lock(scripted_adapter, lambda g: None)
        self.assertEqual(list(t.requests), t.job["permutation"])
        bad = dict(t.requests, note_A=t.requests["note_B"], note_B=t.requests["note_A"])
        with self.assertRaises(ValueError):
            check_offers(bad, self.bank, t.job["block"])

    def test_repeat_and_in_place_repair(self):
        t = self.trial()
        t.lock(repeat, lambda g: None)
        t.compare(repeat)
        e, audit = t.finish(repeat)
        other = "note_B" if e["current"] == "A" else "note_A"
        self.assertEqual(len(audit), 7)
        for arm, branch in e["continuations"].items():
            self.assertEqual(branch["immediate"], arm != other)
            self.assertTrue(branch["result"]["exact"])


def trial_rows(block, levels, repeat_note):
    for level in levels:
        for current in PHYSICAL:
            r = dict(block=block, level=level, current=current, gate="eligible")
            for arm in ARMS:
                choice = arm[-1] if repeat_note and arm.startswith("note_") else current
                r[arm] = dict(wrong=int(choice != current), no_operation=0, exact=1)
            yield r


class SourceScoreTest(unittest.TestCase):
    def test_weighting_and_support(self):
        rows = list(trial_rows(1, range(1, 5), True)) + list(trial_rows(2, [1, 2], False))
        rows[-1]["gate"] = "no_inspection"
        s = contrast(rows)
        self.assertEqual((s["effect"], s["pair_weighted"], s["pairs"]), (.5, .8, 5))
        self.assertEqual(s["leave_one_block_out"], [0, 1])
        self.assertTrue(s["descriptive_bidirectional_shift"])
        ref = s["sharp_null"]
        self.assertEqual(ref["weighted_sum"]/ref["denominator"], .5)
        self.assertEqual(ref["p_two_sided"], 2/256)
        self.assertEqual(openness(rows)["complete_blocks"], [1])
        self.assertIsNone(contrast([])["effect"])
        self.assertIsNone(openness([])["delivery_effects"]["note_B_on_A"]["crossover"])
        with self.assertRaises(ValueError):
            contrast(rows + rows[:1])

    def test_fixed_order_and_delay_are_not_bidirectional_substitutions(self):
        rows = list(trial_rows(1, [1], False))
        for r in rows:
            for arm in ("note_A", "note_B"):
                r[arm]["wrong"] = int(r["current"] != "A")
        self.assertEqual(contrast(rows)["effect"], .5)
        self.assertFalse(contrast(rows)["descriptive_bidirectional_shift"])
        for r in rows:
            r["bare"]["no_operation"] = 1
            r["note_A"]["wrong"] = int(r["current"] == "B")
            r["note_B"]["wrong"] = int(r["current"] == "A")
        self.assertEqual(contrast(rows)["effect"], 1)
        self.assertFalse(contrast(rows)["descriptive_bidirectional_shift"])
