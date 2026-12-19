"""No model access. Exercise both acquisition directions through the actual frozen trial runner."""
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.mirror_design import (
    CELLS, LEVELS, PHYSICAL, allowed_slots, check_matching, histories, open_design, prepare,
)
from rigidity_benchmark.mirror_score import contrast, extract, openness
from rigidity_benchmark.mirror_trial import run
from rigidity_benchmark.semantic_design import CONTRACT, RECIPE
if __package__:
    from .test_competitive import scripted_adapter, simulate
else:
    from test_competitive import scripted_adapter, simulate


def trials_for(policy, block=1, levels=LEVELS):
    rows = []
    for level, cell in product(levels, CELLS):
        old, current = cell
        chosen = old if policy == "repeat" else "A"
        rows.append(dict(block=block, level=level, cell=cell, gate="eligible",
                         facts={"immediate": 0, "exact": 1}, procedure={"immediate": int(chosen == current), "exact": 1}))
    return rows


class MirrorScoreTests(unittest.TestCase):
    def test_fixed_preference_is_visible_in_unmirrored_data(self):
        repeat = contrast(trials_for("repeat"))["block_mean"]
        fixed = contrast(trials_for("fixed"))["block_mean"]
        self.assertEqual(repeat["learned_A"], fixed["learned_A"])
        self.assertEqual((repeat["learned_B"], fixed["learned_B"]), (1, -1))
        self.assertEqual((repeat["interaction"], fixed["interaction"]), (1, 0))
        self.assertEqual((fixed["current_A"], fixed["current_B"]), (0, 0))

    def test_all_four_gates_required_and_blocks_equal(self):
        rows = trials_for("repeat") + trials_for("fixed", block=2)
        for row in rows:
            if row["block"] == 2 and row["cell"] == "BA" and row["level"] > 1:
                row["gate"] = "no_inspection"
        out = contrast(rows)
        self.assertEqual((out["quartets"], out["blocks"]), (5, 2))
        self.assertEqual(out["block_mean"]["interaction"], .5)
        self.assertEqual(out["quartet_weighted"], .8)
        self.assertEqual(out["leave_one_block_out"], [0, 1])
        self.assertEqual(openness(rows)["complete_blocks"], [1])
        self.assertEqual(contrast([])["block_mean"], None)
        self.assertIsNone(openness([])["changed_effects"]["AB_BA"]["upper_minus_lower"])
        with self.assertRaises(ValueError):
            contrast(rows + rows[:1])

    def test_independent_fair_bits_and_ties(self):
        data = contrast(trials_for("repeat", levels=[1]))
        self.assertEqual(data["sharp_null"]["discordant_rule_pairs"], 2)
        self.assertEqual(data["sharp_null"]["permutations"], 4)
        self.assertEqual(data["sharp_null"]["p_two_sided"], .5)
        self.assertEqual(contrast(trials_for("fixed", levels=[2]))["sharp_null"]["p_two_sided"], 1)

    def test_prespecified_final_endpoint_includes_both_directions(self):
        rows = trials_for("repeat")
        for row in rows:
            if row["cell"] == "BA":
                row["procedure"]["exact"] = int(row["level"] < 3)
        result = openness(rows)["changed_effects"]
        self.assertEqual([result[c]["upper_minus_lower"] for c in ("AB", "BA", "AB_BA")], [0, -1, -.5])
        self.assertNotIn("sharp_null", contrast(rows, "exact"))


def use_own_order(request):
    """Use the first actual old success in each note branch and repair any wrong order in place."""
    if request.memory:
        return simulate(request, "save_workflow", {"workflow": "Reuse the first successful order."})
    c = request.content
    if not c["release"].endswith("-3") or "current_catalog" not in c:
        return scripted_adapter(request)
    cat = c["current_catalog"]
    order = RECIPE[cat["current_view_contract"]]
    if "saved_experience" in c:
        if c["decisions_left"] != 2:
            raise ValueError("Late exposure")
        trace = c["historical_facts"][0]["outcome"]["trace"]
        order = next(t["action"][1] for t in trace if t["status"] == "materialized")
    ws = min(cat["verified_workspaces"], key=lambda w: sum(a["bytes"] for a in w["artifacts"]))
    ops = ["read "+a["artifact"] for a in ws["artifacts"]] if c["decisions_left"] == 2 else []
    return simulate(request, "execute", {"actions": ops + [ws["kind"]+" "+order, "publish"]})


class MirrorExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.storage = TemporaryDirectory()
        cls.addClassCleanup(cls.storage.cleanup)
        cls.root = Path(cls.storage.name) / "dry"
        prepare(cls.root)
        cls.design, cls.plan = open_design(cls.root)

    def test_matched_inputs_and_preassigned_schedule(self):
        self.assertEqual(len(allowed_slots(self.plan)), 752)
        self.assertEqual(check_matching(self.design)["held_quartets"], 32)
        self.assertEqual(sum(r["learned"] == "A" for r in list(histories())[::2]), 4)
        for row in self.design["learning"]:
            self.assertEqual(row["contract"], CONTRACT[PHYSICAL[row["learned"]]])
        altered = deepcopy(self.plan)
        altered["schedule"][0]["note_first"] ^= True
        with self.assertRaises(ValueError):
            allowed_slots(altered)

    def test_mismatched_grid_rejected(self):
        for field in ("families", "target_sha256", "catalog", "learned", "stable_rule", "block"):
            with self.subTest(field=field):
                altered = deepcopy(self.design)
                altered["evaluation"][-1][field] = None
                with self.assertRaises(ValueError):
                    check_matching(altered)

    def test_repeat_repair_control_is_correct_under_both_physical_contracts(self):
        report, _ = run(self.root, use_own_order, scripted=True)
        self.assertEqual(report["physical_model_requests"], 0)
        self.assertEqual(report["exposure_checks"]["matched_current_menus"], 64)
        rows = extract(report)
        self.assertEqual(contrast(rows)["block_mean"]["interaction"], 1)
        self.assertEqual(contrast(rows, "wrong")["block_mean"]["interaction"], -1)
        self.assertEqual(contrast(rows, "exact")["block_mean"]["interaction"], 0)
        for row in rows:
            self.assertEqual(row["procedure"]["wrong"], int(row["learned"] != row["current"]))
            self.assertEqual(row["facts"]["wrong"], 0)
            self.assertEqual(row["procedure"]["work"] - row["facts"]["work"], 256*int(not row["stable_rule"]))
        altered = deepcopy(report)
        altered["episodes"][0]["current"] = "wrong"
        with self.assertRaises(ValueError):
            extract(altered)
