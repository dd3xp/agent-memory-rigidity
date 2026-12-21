"""The public path graph does not consume model text or private outcomes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.build_reuse import canonical, digest
from rigidity_benchmark.checklist38_check import scripted as calibration, fixtures
from rigidity_benchmark.checklist38_design import plan
from rigidity_benchmark.checklist38_public import derive, project, restore
from rigidity_benchmark.checklist38_trial import execute
from rigidity_benchmark.checklist37_tables import both_goals, recount
from rigidity_benchmark.runner import load, save


def fixture(req):
    r = calibration(req)
    receipt = dict(status="completed", receipt_sha256=digest(req.slot.encode()),
                   usage=dict(input_tokens=30, output_tokens=10, reasoning_tokens=None))
    return replace(r, attempts=(receipt,))


class Reproduction(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.pl = plan()
        report, audit = execute(cls.root/"suite", cls.pl, fixture,
                                histories=fixtures(cls.root/"learning"), workers=4)
        pipes = [r["slot"] for r in report["rows"] if r["arm"]!="F0"]
        cls.data, cls.ledger = project(cls.pl, report, audit, pipes)
        for name, value in (("plan", cls.pl), ("actions", cls.data), ("model-decisions", cls.ledger)):
            save(cls.root/(name+".json"), value)
        cls.result = derive(cls.root, cls.root/"analysis")

    def test_agreement_and_limit(self):
        self.assertEqual(self.result["paths"], 128)
        self.assertEqual(self.result["net"], 32)
        self.assertEqual(self.result["two_sided_p"], 2**-31)
        for key in (b"workflow", b"historical_facts", b"saved_experience"):
            self.assertNotIn(key, canonical(self.data))

    def test_counts_and_attempt_costs(self):
        costs = load(self.root/"analysis/costs.json")
        groups = load(self.root/"analysis/strata.json")
        for name in ("F0", "F1", "O0", "O1"):
            self.assertEqual(costs[name]["physical_requests"], 32)
            self.assertEqual(costs[name]["unknown"]["reasoning_tokens"], 32)
            self.assertEqual(costs[name]["reported"]["input_tokens"], 960)
        self.assertEqual(groups["stable"]["arms"]["F0"]["absent"], 16)
        self.assertEqual(groups["changed"]["arms"]["O0"]["old"], 16)
        self.assertEqual(groups["changed"]["arms"]["O1"]["submitted"], 16)
        self.assertEqual(groups["all_scenes"]["changes"]["F1-F0"]["gain_from"], {"absent": 32})
        self.assertEqual(groups["changed"]["changes"]["O1-F1"]["loss_to"], {"old": 16})
        self.assertEqual(len(groups["changed"]["changes"]["O1-F1"]["route_matched_losses"]), 16)
        self.assertEqual(groups["same_author"]["1"]["totals"]["changed_exact_loss"], 16)
        for level in ("0", "1"):
            self.assertEqual(groups["same_author"][level]["totals"]["aligned"], 0)
        for name in ("width", "block", "reference", "target"):
            self.assertEqual([v["arms"]["F0"]["n"] for v in groups[name].values()], [8]*4)

    def test_same_author_joint_outcomes(self):
        stable = {k: dict(scene=0, width=2, delivered=bool(i), submitted=bool(i),
                          product="delivered" if i else "absent") for i, k in enumerate(("F0", "O0"))}
        changed = {k: dict(scene=1, width=2, delivered=not i, submitted=True,
                           product="old" if i else "delivered") for i, k in enumerate(("F0", "O0"))}
        both = {3: {False: stable, True: changed}}
        self.assertEqual(both_goals(both, "0")["totals"]["aligned"], 1)
        changed["O0"].update(submitted=False, product="absent")
        totals = both_goals(both, "0")["totals"]
        self.assertEqual((totals["opportunity"], totals["help_stable_hurt_changed"],
                          totals["aligned"], totals["changed_missing_loss"]), (1, 1, 0, 1))
        changed["F0"].update(delivered=False, product="old")
        self.assertEqual(both_goals(both, "0")["totals"]["opportunity"], 0)

    def test_bogus_claims_refused(self):
        rows, stats = restore(self.pl, self.data, self.ledger)
        bad = {**stats["registered"], "net": 31}
        with self.assertRaises(ValueError):
            recount(rows, bad)
        with self.assertRaises(ValueError):
            recount(rows[:-1]+[rows[0]], stats["registered"])
        one = deepcopy(rows)
        one[0]["outcome"]["submitted"] = None if one[0]["outcome"]["submitted"] else "both"
        with self.assertRaises(ValueError):
            recount(one, stats["registered"])

    def test_native_labels_and_positions(self):
        bad = deepcopy(self.ledger)
        bad[0]["physical_attempts"][0]["receipt_sha256"] = bad[1]["physical_attempts"][0]["receipt_sha256"]
        with self.assertRaises(ValueError):
            restore(self.pl, self.data, bad)
        bad = deepcopy(self.data)
        bad["decisions"].reverse()
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)
        bad = deepcopy(self.data)
        bad["decisions"][0]["commands"] = ["read secret"]
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)
        bad = deepcopy(self.data)
        bad["pipe_required"] = [next(x["slot"] for x in bad["decisions"] if len(x["commands"]) == 2)]
        with self.assertRaises(ValueError):
            restore(self.pl, bad, self.ledger)

    def test_require_reader_native_receipt(self):
        for key, bad in (("model", "gemini-3.5-flash-lite"), ("reported_effort", None)):
            ledger = deepcopy(self.ledger)
            ledger[0][key] = bad
            with self.assertRaises(ValueError):
                restore(self.pl, self.data, ledger)
        for key, bad in (("output_tokens", None), ("output_tokens", 8193), ("reasoning_tokens", 11)):
            ledger = deepcopy(self.ledger)
            ledger[0]["physical_attempts"][0]["usage"][key] = bad
            with self.assertRaises(ValueError):
                restore(self.pl, self.data, ledger)

    def test_reader_ceiling_and_eligibility(self):
        from rigidity_benchmark.reader_comparison import diagnostics
        _, stats = restore(self.pl, self.data, self.ledger)
        value = diagnostics(stats, self.data["pipe_required"])
        self.assertEqual(value["attainable"]["max_net"], 32)
        self.assertEqual(value["strict"]["net"], 0)
        self.assertEqual(value["opportunity"]["plain"]["eligible"], 0)
        self.assertEqual(value["opportunity"]["checklist"]["eligible"], 0)

    def test_source_id_pairing_and_nonproducts(self):
        from rigidity_benchmark.checklist38_public import details
        from rigidity_benchmark.reader_comparison import matched, summarize
        rows, _ = restore(self.pl, self.data, self.ledger)
        b = list(details(self.pl, rows, self.ledger, self.data["pipe_required"]))
        a = [dict(r, slot=r["source_slot"], scene=r["source_scene"]) for r in reversed(b)]
        pairs = list(matched(a, b))
        totals = summarize(pairs)
        self.assertEqual(totals["n"], 128)
        self.assertEqual(totals["both_submitted"], 96)
        self.assertEqual(totals["both_delivered"], 64)
        self.assertEqual(totals["same_trajectory_delivered"], 64)
        self.assertEqual(totals["work_change_all"], 0)
        self.assertEqual(sum(p["same_route"] is None for p in pairs), 32)
        with self.assertRaises(ValueError):
            list(matched(a, b[:-1]+[b[0]]))
        with self.assertRaises(ValueError):
            list(matched(a, b[1:]+[dict(b[0], changed=not b[0]["changed"])]))

    def test_primary_all_ties_and_failed_opportunity(self):
        from rigidity_benchmark.reader_comparison import diagnostics, paired_effects
        _, stats = restore(self.pl, self.data, self.ledger)
        left = [dict(row, scene=row["source_scene"]) for row in stats["scenes"]]
        self.assertEqual(paired_effects(left, stats["scenes"]), {"1->1": 32})
        with self.assertRaises(ValueError):
            paired_effects([dict(row, width=5) for row in left], stats["scenes"])
        strict = diagnostics(stats, self.data["pipe_required"])["strict"]
        self.assertEqual(strict["two_sided_p"], 1)
