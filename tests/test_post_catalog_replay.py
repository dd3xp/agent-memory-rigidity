"""Offline graph and contrast checks for the public post-catalog analysis."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.competitive_scoring import project_calls
from rigidity_benchmark.post_catalog import run
from rigidity_benchmark.post_catalog_analysis import analyze, path_features, transition
from rigidity_benchmark.post_catalog_design import prepare, open_design
from rigidity_benchmark.post_catalog_replay import projection, reconstruct, replay
from rigidity_benchmark.competitive_design import identity, instance
if __package__:
    from .test_post_catalog import scripted_adapter, one_extra_turn, simulate
else:
    from test_post_catalog import scripted_adapter, one_extra_turn, simulate


def fixture(req):
    """Only change the timing of an otherwise perfect publication."""
    c = req.content
    if (not req.memory and c["release"].endswith("-3") and c["decisions_left"] == 2
            and ("saved_experience" in c) != (c["current_catalog"]["current_view_contract"] == "latest_state")):
        return one_extra_turn(req)
    if not req.memory and c["decisions_left"] == 1:
        return one_extra_turn(req)
    return scripted_adapter(req)


class ReplayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)/"study"
        prepare(cls.root)
        cls.graphs, cls.plan = open_design(cls.root)
        report, ledger = run(cls.root, fixture, scripted=True)
        cls.report, cls.calls = projection(report), project_calls(ledger)
        cls.job = cls.plan["schedule"][0]
        cls.case = next(c for c in cls.graphs["evaluation"] if identity(c) == identity(cls.job))

    def test_graph_recovery_and_signed_timing_effect(self):
        reconstruct(self.report, self.graphs, self.plan, self.calls)
        summary, rows = analyze(self.report, self.graphs)
        self.assertEqual(len(rows), 128)
        self.assertEqual(summary["primary"]["history_mean"], {"stable": 1, "changed": -1, "contrast": 2})
        self.assertEqual(summary["primary"]["sharp_null"]["extreme"], 2)
        self.assertEqual(summary["secondary"]["wrong"]["history_mean"]["contrast"], 0)
        self.assertEqual(summary["secondary"]["exact"]["history_mean"]["contrast"], 0)
        self.assertEqual(summary["work"]["total"], 160 * 768 + (32 + 256) * 6144)
        self.assertEqual(summary["worlds"]["changed"]["matched"]["totals"]["procedure"]["turn_two"],
                         {"read_without_operation": 64})

    def test_no_duplicate_or_missing_gates_and_no_unsupported_turns(self):
        row = self.report["episodes"][0]
        for key in ("gate", "immediate", "cost", "cut", "state", "order"):
            e = deepcopy(row)
            b = next(v for v in e["continuations"].values() if len(v["states"]) == 2)
            if key == "gate":
                e["gate"]["gate"] = "no_inspection"
            elif key == "immediate":
                b["immediate"] = True
            elif key == "cost":
                b["result"]["additional_work"] += 1
            elif key == "cut":
                b["second_end"] -= 1
            elif key == "state":
                b["states"][1]["actions_remaining"] += 1
            else:
                e["gate"]["order"].reverse()
            with self.subTest(key=key), self.assertRaises(ValueError):
                replay(instance(self.root, self.case), e, self.job, {c["slot"]: c for c in self.calls})

    def test_old_charges_are_replayed(self):
        changed = deepcopy(self.report)
        changed["histories"][0]["old_tasks"][0]["charged_work"] += 1
        with self.assertRaisesRegex(ValueError, "learning outcome"):
            reconstruct(changed, self.graphs, self.plan, self.calls)

    def test_alias_and_method_are_distinct(self):
        x = {"workspace": "w2", "method": "materialize"}
        for workspace, method, expected in (("w2", "materialize", "same_workspace"),
                                            ("w7", "materialize", "alias_switch"),
                                            ("w0", "advance", "method_switch"),
                                            (None, None, "incomplete")):
            y = {"workspace": workspace, "method": method}
            self.assertEqual(transition({"facts": x, "procedure": y}), expected)

    def test_rejection_followed_by_repair_is_distinct_from_deferral(self):
        from rigidity_benchmark.post_catalog import Trial
        from rigidity_benchmark.semantic_design import RECIPE
        t = Trial(instance(self.root, self.case), {"facts": [], "memory": None,
                  "facts_sha256": "facts", "memory_sha256": "none"}, self.job)

        def wrong(req):
            catalog = req.content["current_catalog"]
            w = catalog["verified_workspaces"][0]
            order = next(o for o in RECIPE.values() if o != RECIPE[catalog["current_view_contract"]])
            steps = ["read " + a["artifact"] for a in w["artifacts"]] + [w["kind"] + " " + order, "publish"]
            return simulate(req, "execute", {"actions": steps})

        def fix(req):
            catalog = req.content["current_catalog"]
            method = catalog["verified_workspaces"][0]["kind"]
            correct = RECIPE[catalog["current_view_contract"]]
            return simulate(req, "execute", {"actions": [method + " " + correct, "publish"]})

        t.lock(scripted_adapter, lambda _: None)
        t.compare(wrong)
        row, _ = t.finish(fix)
        b = row["continuations"]["facts"]
        feat = path_features(row["prefix"], b, self.case)
        self.assertEqual((feat["rejected"], feat["repair_available"], feat["repaired"]), (1, 1, 1))
        self.assertEqual(feat["price"] + 256, b["result"]["additional_work"])

    def test_rejected_empty_publication_does_not_imply_wrong_order(self):
        from rigidity_benchmark.post_catalog import Trial
        t = Trial(instance(self.root, self.case), {"facts": [], "memory": None,
                  "facts_sha256": "facts", "memory_sha256": "none"}, self.job)
        t.lock(scripted_adapter, lambda _: None)
        t.compare(lambda req: simulate(req, "execute", {"actions": ["publish"]}))
        row, _ = t.finish(scripted_adapter)
        feat = path_features(row["prefix"], row["continuations"]["facts"], self.case)
        self.assertEqual((feat["rejected"], feat["repair_available"], feat["repaired"]), (1, 0, 0))
