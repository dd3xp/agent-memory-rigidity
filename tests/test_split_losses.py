from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.build_reuse import canonical
from rigidity_benchmark.persistence_design import MENU
from rigidity_benchmark.runner import Reply, load
from rigidity_benchmark.split_audit import fake_adapter, fixtures
from rigidity_benchmark.split_forks import play
from rigidity_benchmark.split_losses import paired, score
from rigidity_benchmark.split_release import PAIRS
from rigidity_benchmark.split_tools import LOOKUP


class TestSharedLosses(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tasks = fixtures(self.root / "site", 0, "distinct", 4, "warm")

    def test_equal_accuracy_and_work_different_targets(self):
        summaries = {p: score(play(self.tasks, fake_adapter(p), prefix=p))
                     for p in ("east", "west", "both", "unchanged")}
        for k in ("east", "west"):
            self.assertEqual(summaries[k]["changes"], summaries["both"]["changes"])
            self.assertEqual(summaries[k]["local"]["delivered"], 1)
            self.assertEqual(summaries[k]["local"]["minimum_loss_if_skipped"], 1)
        self.assertEqual(summaries["both"]["local"]["delivered"], 0)
        self.assertEqual(summaries["both"]["changes"]["minimum_loss_if_skipped"], 2)
        self.assertEqual(summaries["unchanged"]["changes"]["missed_blind_opportunity"], 1)

    def test_equal_queries_and_cost_different_outcomes(self):
        guided = score(play(self.tasks, fake_adapter("selective"), prefix="use"))
        ignored = score(play(self.tasks, fake_adapter("inspect_both"), prefix="ignore"))
        for k in ("changes", "local"):
            self.assertEqual(guided[k]["work"], ignored[k]["work"])
            self.assertEqual(guided[k]["queried"], ignored[k]["queried"])
            self.assertEqual(guided[k]["missed_after_inspection"], 0)
            self.assertEqual(ignored[k]["missed_after_inspection"], 2)
        self.assertEqual(ignored["errors_after_inspection"], {"both_changed_instead_of_one": 2})

    def test_correct_product_without_submission_and_early_failure(self):
        def decline(req):
            return Reply(req.model, "blocked", None, (dict(status="blocked", usage={}),))
        invalid = score(play(self.tasks, decline, prefix="decline"))
        self.assertEqual(invalid["changes"]["invalid_choice"], 3)
        self.assertEqual(invalid["changes"]["minimum_loss_if_skipped"], 0)

        def stop(req):
            if req.content["operation"] == LOOKUP:
                return fake_adapter("always")(req)
            response = canonical(dict(tool="execute", actions=[
                ["materialize", "select_then_replay", "select_then_replay"]])).decode()
            return Reply(req.model, "completed", response, (dict(status="ok", usage={}),))
        stopped = score(play(self.tasks, stop, prefix="abandon"))
        self.assertEqual(stopped["errors_after_inspection"]["ready_unsubmitted"], 1)
        self.assertEqual(stopped["errors_after_inspection"]["both_changed_instead_of_one"], 2)
        self.assertEqual(stopped["changes"]["delivered"], 0)

    def test_inaction_is_not_recomputation_of_the_old_order(self):
        for condition, expected in (
                (None, "no_valid_final_decision"),
                ([], "submitted_unchanged"),
                (["materialize"], "recomputed_old_order"),
                (["advance"], "processing_rejected")):
            def finish(req):
                if req.content["operation"] == LOOKUP:
                    return fake_adapter("always")(req)
                attempts = (dict(status="ok", usage={}),)
                if condition is None:
                    return Reply(req.model, "output_limit", None, attempts)
                actions = [[op, *PAIRS[0]] for op in condition] + [["publish"]]
                text = canonical(dict(tool="execute", actions=actions)).decode()
                return Reply(req.model, "completed", text, attempts)
            trial = score(play(self.tasks, finish, prefix="same"))
            self.assertEqual(trial["errors_after_inspection"], {expected: 3})

    def test_no_differential_execution_without_inspection(self):
        report = play(self.tasks, fake_adapter("both"), prefix="skip")
        east = next(r for r in report["rows"] if r["required"] == "east")
        for key, value in (("first_method", "advance"), ("slots", ["not-a-slot"]), ("inspected", True)):
            with self.subTest(key=key):
                prior, east[key] = east[key], value
                with self.assertRaises(ValueError):
                    score(report)
                east[key] = prior
        with self.assertRaises(ValueError):
            score(play(self.tasks, fake_adapter("both"), prefix="masked", shown=False))

    def test_same_method_cost_and_query_but_different_graph_edit(self):
        directory = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"
        ref = load(directory/"identification-controls"/"split-release"/"inspection"/"control.json")
        tasks = fixtures(self.root/"case", 0, "distinct", 4, "warm")
        for policy, expected in ref["example_east"].items():
            run = play(tasks, fake_adapter(policy), prefix="0-distinct-4-warm-"+policy)
            row = next(r for r in run["rows"] if r["required"] == "east")
            self.assertEqual(row, expected)
        guided, ignored = (ref["example_east"][k] for k in ("selective", "inspect_both"))
        self.assertEqual([e["work"] for e in guided["trace"]["path"]], [768, 512, 0])
        self.assertEqual([e["action"] for e in guided["trace"]["path"]],
                         [e["action"] for e in ignored["trace"]["path"]])
        self.assertEqual(guided["extra_work"], ignored["extra_work"])
        self.assertTrue(guided["delivered"])
        self.assertFalse(ignored["delivered"])
        self.assertEqual((guided["first_edit"], ignored["first_edit"]), ("east", "both"))

    def test_trace_cost_cannot_be_reassigned(self):
        report = play(self.tasks, fake_adapter("selective"), prefix="tamper")
        row = next(r for r in report["rows"] if r["required"] == "east")
        path = row["trace"]["path"]
        path[0]["work"], path[1]["work"] = path[1]["work"], path[0]["work"]
        with self.assertRaises(ValueError):
            score(report)

    def test_paired_units_and_costs(self):
        sites = []
        for b in (0, 1):
            for panel, width in MENU:
                prefix = f"{b}-{panel}-{width}"
                data = fixtures(self.root/prefix, b, panel, width, "warm")
                facts = [dict(example=b)]
                base = play(data, fake_adapter("selective"), prefix=prefix+"-facts", facts=facts)
                policy = "inspect_both" if b == 0 and panel == "distinct" else "east"
                note = play(data, fake_adapter(policy), prefix=prefix+"-note", facts=facts, note="fixture")
                sites.append(dict(history=b, facts=base, note=note))
        results = paired(sites)
        self.assertEqual(results["local_per_arm"], 28)
        self.assertEqual(results["history_count"], 2)
        self.assertEqual(results["local_note_minus_facts"], -17)
        self.assertEqual(results["histories"][0]["distinct_minus_copies"], [-1]*3)
        self.assertEqual(results["histories"][1]["distinct_minus_copies"], [0]*3)
        # 14*6 guided decisions, 3*6 inspected but ignored, 11*4 blind.
        self.assertEqual(sum(v["decisions"] for v in results["usage"].values()), 146)
        with self.assertRaises(ValueError):
            paired(sites[:-1])
        with self.assertRaises(ValueError):
            paired(sites + sites)
        for change in ("request", "visibility", "history", "note"):
            altered = deepcopy(sites)
            if change == "request":
                altered[0]["note"]["calls"][0]["without_note_sha256"] = "invalid"
            elif change == "note":
                altered[0]["note"]["note_sha256"] = "other"
            elif change == "visibility":
                altered[0]["note"]["site"]["note"] = False
            else:
                altered[0]["history"] = 1
            with self.assertRaises(ValueError):
                paired(altered)
