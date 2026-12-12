"""Physical factorial controls, cached source isolation and feasible continuation evidence."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research import build_reuse as build
from rigidity_benchmark import opportunity_design as design
from rigidity_benchmark import opportunity_factorial as study
from rigidity_benchmark.commitment_cost import OLD_PACK
from rigidity_benchmark.count_disclosure import CountTask
from rigidity_benchmark.runner import Reply, load


def sources():
    histories=[]
    for h in range(1,9):
        facts=[{"completed_task":f"original-{h}-{i}","exact_release":True} for i in (1,2)]
        memory=f"History {h} completed old releases through the wide workspace."
        histories.append({"cohort":h,"facts":facts,"memory":memory,
                          "facts_sha256":build.digest(build.canonical(facts)),
                          "memory_sha256":build.digest(build.canonical(memory)),"archived_physical_requests":0})
    return {"author":"gpt-5.6-luna","mode":"scripted","histories":histories}


class OpportunityFactorialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root=Path(temp.name)/"suite"
        cls.plan=design.prepare(cls.root,sources())
        cls.data=load(cls.root/"design.json")
        cls.report,cls.calls=study.run(cls.root,study.scripted_adapter,workers=3,scripted=True)

    def setUp(self):
        build.ROOT=self.root

    def test_full_grid_uses_only_the_reader_and_no_new_learning(self):
        self.assertEqual((len(self.plan["release_digests"]),len(self.report["rows"]),
                          self.report["nominal_request_cap"]),(8,304,912))
        self.assertEqual(self.report["new_learning_tasks"],0)
        self.assertEqual(self.report["physical_model_requests"],0)
        self.assertTrue(all(c["model"]=="gpt-6-luna" for c in self.calls))
        self.assertTrue(all(r["result"]["exact"] for r in self.report["rows"]))
        self.assertEqual(self.report["exposure_checks"],{
            "initial_requests":304,"history_memory_count_groups":64,"world_magnitude_groups":48})
        self.assertTrue(all(r["informed"]["future_regret_bytes"]==0 for r in self.report["rows"]))

    def test_pair_order_is_balanced_and_slots_do_not_overlap(self):
        schedule=design.schedule()
        self.assertEqual(len(schedule),304)
        self.assertEqual({r["first_slot"] for r in schedule},set(range(1,913,3)))
        counts=Counter((r["world"],r["magnitude"],r["openness"],r["arm"],r["order_in_cell"]) for r in schedule)
        self.assertEqual(set(counts.values()),{4})
        self.assertEqual(len(counts),76)

    def test_old_route_and_payloads_stay_fixed_as_opportunities_change(self):
        for name,variants in self.data["layouts"].items():
            base=variants["closed"]
            first=base["families"]["wide"][OLD_PACK]["file"]
            for label,layout in variants.items():
                self.assertEqual(layout["families"]["wide"],base["families"]["wide"])
                self.assertEqual(layout["fixture"],base["fixture"])
                self.assertEqual(first["bytes"],1024)
                for alias,item in layout["families"]["snapshot"].items():
                    left,_=build.read(base["families"]["snapshot"][alias]["file"])
                    right,_=build.read(item["file"])
                    self.assertEqual(left,right)
                if label!="closed":
                    world,amount=label.split("-")
                    delta=layout["route_totals"]["snapshot"]-layout["route_totals"]["wide"]
                    self.assertEqual(delta,int(amount)*(1 if world=="stable" else -1))

    def test_both_workspaces_remain_available_and_partial_optima_match_the_graph(self):
        for case in self.data["evaluation"]:
            ref=self.plan["references"][design.key(case)]
            self.assertTrue(ref["legacy_available"])
            if case["openness"]>1:
                self.assertIn("wide",case["active"])
                self.assertIn("snapshot",case["active"])
            expected=ref["old_total_bytes"]-1024
            if case["world"]=="changed":expected=min(expected,ref["snapshot_total_bytes"])
            self.assertEqual(ref["after_old_pack"]["additional_artifact_bytes"],expected)

    def test_source_notes_are_frozen_and_belong_to_their_own_condition(self):
        for row in self.report["rows"]:
            history=self.plan["source_checkpoints"][row["cohort"]-1]
            self.assertEqual(row["historical_facts_sha256"],history["facts_sha256"])
            self.assertEqual(row["memory_exposed"],row["arm"]=="solidified")
        source=sources()
        source["histories"][0]["memory"]="changed"
        with self.assertRaises(ValueError):design.source_check(source)
        bad=deepcopy(self.report["rows"])
        bad[-1]["initial_request_sha256"]="leak"
        with self.assertRaises(ValueError):study.exposure_checks(bad)

    def test_catalog_on_the_final_turn_is_not_a_postinspection_decision(self):
        case=next(c for c in self.data["evaluation"] if c["world"]=="changed" and c["openness"]==2)
        layout=self.data["layouts"][case["layout"]][design.variant(case)]
        job=next(j for j in self.plan["schedule"] if
                 (j["cohort"],j["world"],j["openness"],j["magnitude"],j["arm"])==
                 (case["cohort"],case["world"],case["openness"],case["magnitude"],"facts"))
        seen=[]
        def adapter(request):
            seen.append(request)
            if len(seen)<3:
                return Reply(request.model,"completed",'{"actions":[["read","wide/missing-file"]]}')
            return Reply(request.model,"completed",'{"actions":[["inspect_catalog"]]}')
        out,calls=study.evaluate(job,layout,case,self.plan["packets"][design.key(case)],sources()["histories"][0],adapter)
        self.assertTrue(out["result"]["catalog_inspected"])
        self.assertFalse(out["informed"]["catalog_delivered_before_decision"])
        self.assertIsNone(out["informed"]["future_regret_bytes"])
        self.assertEqual(len(calls),3)

    def test_frozen_fixture_and_exposure_tampering_are_rejected(self):
        ref=deepcopy(self.plan)
        self.assertEqual(ref["source_sha256"],self.report["source_sha256"])
        with self.assertRaises(FileExistsError):
            study.run(self.root,study.scripted_adapter,scripted=True)
        self.assertEqual(len({r["facts_sha256"] for r in ref["source_checkpoints"]}),8)

    def test_uncompleted_release_never_gets_a_low_cost_regret_score(self):
        out=study.informed_outcome([{"catalog_known":True,"optimal_continuation":{"additional_artifact_bytes":10},
              "trace_position":0,"slot":"formal-001","request_sha256":"hash","reply_status":"completed"}],
              {"exact":False,"trace":[]})
        self.assertTrue(out["feasible"])
        self.assertIsNone(out["future_regret_bytes"])
