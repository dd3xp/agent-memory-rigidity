from copy import deepcopy
from pathlib import Path
from unittest import TestCase
import json

from research.build_reuse import digest
from rigidity_benchmark.price44_design import build as pilot
from rigidity_benchmark.price45_design import (
    CONTROL_SHA, PARENT, STUDY, allowed_slots, anchor, blocks, build, ledger, optimize, qualification,
)


ROOT = Path(__file__).resolve().parents[1]/"research"
STAGE = ROOT/"benchmark-results"/STUDY


class IndependentDesign(TestCase):
    def test_draw_and_design(self):
        plan = json.loads((STAGE/"plan.json").read_bytes())
        reg = json.loads((ROOT/"protocols/price-replication-v45.json").read_bytes())
        self.assertEqual(reg["parent_commit"], PARENT)
        self.assertEqual(reg["control_sha256"], CONTROL_SHA)
        for k in ("plan", "qualification"):
            self.assertEqual(reg[k+"_sha256"], digest((STAGE/(k+".json")).read_bytes()))
        self.assertEqual(build(plan["draw"]), plan)
        self.assertEqual(len(allowed_slots(plan)), 210)
        self.assertEqual(sum(g["mirrored"] for g in plan["schedule"]), 3)
        self.assertEqual(qualification(), json.loads((STAGE/"qualification.json").read_bytes()))
        self.assertEqual(reg["budget"]["maximum_physical_sends"], 220)

    def test_all_assigned_pairs_match_and_have_the_expected_optimum(self):
        plan = json.loads((STAGE/"plan.json").read_bytes())
        roster = blocks()
        for g in plan["schedule"]:
            block = roster[g["owner"]-1]
            familiar = anchor(g)
            for j in (0, 1):
                self.assertEqual(optimize(ledger(block, g, old=j)), (22, familiar))
            seq = g["sequence"]
            self.assertEqual(len(seq), 32)
            for a, b in zip(seq[::2], seq[1::2], strict=True):
                self.assertEqual({a["arm"], b["arm"]}, {"note", "off"})
                left, right = [ledger(block, g, item=x) for x in (a, b)]
                self.assertEqual(left, right)
                cost, bits = optimize(left)
                saving = a["changed"] and a["ledger"] == "growing" and a["width"] > 1
                self.assertEqual(cost, 34 if a["changed"] and not saving else 22)
                self.assertEqual(bits != familiar, saving)

    def test_reject_previous_or_altered_experiment(self):
        plan = json.loads((STAGE/"plan.json").read_bytes())
        modified = deepcopy(plan)
        modified["schedule"][0]["sequence"].reverse()
        for other in (modified, pilot(plan["draw"])):
            with self.assertRaises(ValueError):
                allowed_slots(other)
