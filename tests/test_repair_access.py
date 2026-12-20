import unittest
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.repair_access_design import (
    ACCESS, CALL_CAP, NOTES, RULE, SITES, STUDY, admission, make_plan, permissions,
    reconstruct, restrict_reads, verify_graph,
)
from rigidity_benchmark.repair_access_score import flip_distribution, primary, replay, summary
from rigidity_benchmark.repair_access_trial import bind, execute
from rigidity_benchmark.runner import Reply, load
from rigidity_benchmark.semantic_design import RECIPE

if __package__:
    from .test_localization import PARENT, fixture_inputs, simulate
else:
    from test_localization import PARENT, fixture_inputs, simulate


def controlled(req):
    data = req.content
    if "saved_experience" not in data:
        return Reply(req.model, "completed", "invalid")
    method, wrong = data["actual_tool_receipts"][-2]["action"]
    right = RECIPE[data["current_catalog"]["current_view_contract"]]
    order = right if sum(data["read_permissions"].values()) == 1 else wrong
    return simulate(req, "execute", {"actions": [method+" "+order, "publish"]})


def change_workspace(req, *, reset=True, correct=True):
    data = req.content
    catalog = data["current_catalog"]
    item = next(w for w in catalog["verified_workspaces"] if w["workspace"] != data["state"]["workspace"])
    order = (RECIPE[catalog["current_view_contract"]] if correct
             else data["actual_tool_receipts"][-2]["action"][1])
    actions = (["reset"] if reset else []) + ["read "+f["artifact"] for f in item["artifacts"]]
    return simulate(req, "execute", {"actions": actions + [item["kind"]+" "+order, "publish"]})


class TestRepairAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.sites = reconstruct(PARENT, Path(tmp.name)/"worlds")
        cls.original = make_plan(cls.sites)
        cls.notes = fixture_inputs(cls.sites)
        cls.plan = make_plan(cls.sites)

    def batch(self, adapter):
        with TemporaryDirectory() as tmp:
            report, calls = execute(Path(tmp), self.sites, self.plan, self.notes, adapter, workers=4)
            self.assertEqual(len(list(Path(tmp).glob("formal-*.json"))), CALL_CAP)
        self.assertEqual(len(calls), CALL_CAP)
        self.assertTrue(all(not c["physical_attempts"] for c in calls))
        return report, calls

    def test_frozen_parents_and_both_graphs(self):
        directory = PARENT.parent/STUDY
        self.assertEqual(load(directory/"plan.json"), self.original)
        qualification = load(directory/"qualification.json")
        self.assertEqual(qualification["plan_sha256"], digest(canonical(self.original)+b"\n"))
        eligible, controls = admission(self.sites)
        self.assertEqual((len(eligible), len(controls)), (54, 6))
        checks = Counter()
        for folder, (task, _, _) in self.sites.items():
            before = deepcopy(task)
            self.assertEqual(permissions(task, "local") == permissions(task, "open"), folder in controls)
            checks.update(verify_graph(task))
            self.assertEqual(task, before)
            self.assertEqual(len(restrict_reads(task, "local").families), 1)
        self.assertEqual(dict(checks), qualification["checks"])
        self.assertEqual(checks["direct_repairs"], 120)
        with self.assertRaises(ValueError):
            admission(eligible)

    def test_transport_fields_and_schedule(self):
        locked = bind(self.sites, self.plan, self.notes)
        for folder, group in locked.items():
            task = self.sites[folder][0]
            contexts = set()
            for name, req in group.items():
                data = deepcopy(req.content)
                note, mode = name.split("_")
                self.assertEqual(data["decisions_left"], 1)
                self.assertEqual(data["state"]["actions_left"], 15)
                self.assertNotIn("rejection_notice", data)
                self.assertEqual(data["rules"].pop("repair_access"), RULE)
                self.assertEqual(data.pop("read_permissions"), permissions(task, mode))
                self.assertEqual("saved_experience" in data, note == "keep")
                data.pop("saved_experience", None)
                contexts.add(canonical(data))
            self.assertEqual(len(contexts), 1)
            for note in NOTES:
                wires = [group[note+"_"+k].wire_bytes() for k in ACCESS]
                self.assertEqual(len(wires[0]), len(wires[1]))
                self.assertNotEqual(wires[0], wires[1])
        for mutation in ("sequence", "permissions"):
            bad = deepcopy(self.plan)
            row = bad["schedule"][3]
            if mutation == "sequence":
                row[mutation].reverse()
            else:
                row[mutation]["local"] = row[mutation]["open"]
            with self.assertRaises(ValueError):
                bind(self.sites, bad, self.notes)
        with self.assertRaises(ValueError):
            bind(self.sites, self.plan, dict.fromkeys(self.notes, "not the saved text"))

    def test_conditional_flip_distribution(self):
        differences = [2, -1, 0, 1, 1, -2]
        exact = Counter(sum(x*s for x, s in zip(differences, signs))
                        for signs in product([-1, 1], repeat=len(differences)))
        self.assertEqual(flip_distribution(differences), exact)

    def test_correction_and_replay(self):
        report, calls = self.batch(controlled)
        rows = replay(self.sites, self.plan, report, calls)
        stats = summary(rows)
        self.assertEqual(stats["primary"]["difference"], 1)
        self.assertEqual(stats["primary"]["p_two_sided"], 2 / 2**27)
        self.assertEqual(stats["totals"]["withdraw_open"]["none"], SITES)
        self.assertEqual(stats["totals"]["keep_open"]["repeat"], SITES)
        self.assertEqual(stats["totals"]["keep_local"]["work"], SITES*256)
        self.assertEqual(stats["decomposition"]["keep"]["common_open_graph_difference"], SITES)
        with self.assertRaises(ValueError):
            replay(self.sites, self.plan, report, calls[:-1])
        with self.assertRaises(ValueError):
            primary(rows[:-1]+rows[:1])
        for k, val in (("first_visibility", "other"), ("keep_first", "other"), ("position_group", 0)):
            with self.assertRaises(ValueError):
                primary([rows[0] | {k: val}] + rows[1:])
        bad = deepcopy(report)
        bad["sites"][0]["results"]["keep_local"]["submitted"]["actions"].pop()
        with self.assertRaises(ValueError):
            replay(self.sites, self.plan, bad, calls)
        calls[0]["request_sha256"] = "tampered"
        with self.assertRaises(ValueError):
            replay(self.sites, self.plan, report, calls)

    def test_access_loss_without_a_plan_change(self):
        report, calls = self.batch(change_workspace)
        stats = summary(replay(self.sites, self.plan, report, calls))
        for note in NOTES:
            local, opened = [stats["totals"][note+"_"+k] for k in ACCESS]
            for k in ("alternate_read", "blocked", "binding", "none", "declared_switch"):
                self.assertEqual(local[k], SITES, k)
            self.assertEqual(opened["work"], 6144*SITES)
            self.assertEqual(opened["moved"], SITES)
            self.assertEqual(stats["decomposition"][note], dict(
                common_open_graph_difference=0, blocked_correct_deliveries=SITES, actual_difference=-SITES))

    def test_blocked_repeat_is_not_a_correction(self):
        report, calls = self.batch(lambda req: change_workspace(
            req, correct=False, reset="saved_experience" in req.content))
        stats = summary(replay(self.sites, self.plan, report, calls))
        self.assertEqual(stats["totals"]["keep_local"]["declared_repeat"], SITES)
        self.assertEqual(stats["totals"]["keep_local"]["repeat"], 0)
        self.assertEqual(stats["totals"]["keep_open"]["repeat"], SITES)
        self.assertEqual(stats["totals"]["withdraw_local"]["blocked"], SITES)
        self.assertEqual(stats["totals"]["withdraw_local"]["binding"], 0)
        self.assertEqual(stats["primary"]["p_two_sided"], 1)
        self.assertEqual(stats["primary"]["informative_groups"], 0)
