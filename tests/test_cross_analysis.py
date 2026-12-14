from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.cross_model import prepare,run,scripted_adapter,public_report
from rigidity_benchmark.cross_analysis import reconstruct,derive,project_ledger
from rigidity_benchmark.cross_diagnostics import describe,informed_details,interface_details


class CrossAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        with TemporaryDirectory() as d:
            root=Path(d)/"suite";cls.plan=prepare(root)
            report,audit=run(root,scripted_adapter,scripted=True)
            cls.graphs=json.loads((root/"design.json").read_bytes())
            cls.public=public_report(report)
            # This synthetic unit-test fixture has no physical model calls.
            cls.public["mode"]="model"
            cls.ledger=project_ledger(audit)
        cls.rows=reconstruct(cls.public,cls.plan,cls.graphs,cls.ledger)

    def test_every_assignment_and_cost_pair_remain_in_full_zero_effect_fixture(self):
        result,pairs,histories=derive(self.rows)
        self.assertEqual(len(self.rows),256)
        self.assertEqual(len(pairs),128)
        self.assertEqual(len(histories),8)
        self.assertTrue(all(v["histories"]==8 and v["mean"]==0 for v in result["primary"].values()))
        self.assertTrue(all(p["joint_exact"] and p["charged_work_difference"]==0 for p in pairs))

    def test_one_failed_transfer_procedure_stays_in_endpoint_and_cannot_save_cost(self):
        rows=deepcopy(self.rows)
        chosen=next(r for r in rows if (r["cohort"],r["reader_kind"],r["world"],r["openness"],r["arm"])==
                    (1,"transfer","changed",8,"procedure"))
        chosen["exact"]=False
        result,pairs,histories=derive(rows)
        self.assertEqual(result["primary"]["changed_minus_stable_transfer_gap"]["mean"],-1/32)
        self.assertEqual(result["primary"]["changed_minus_stable_transfer_gap"]["histories"],8)
        pair=next(p for p in pairs if (p["cohort"],p["reader_kind"],p["world"],p["openness"])==(1,"transfer","changed",8))
        self.assertIsNone(pair["charged_work_difference"])
        self.assertFalse(pair["joint_exact"])
        # Dropping an even-source history keeps equal source-model weights.
        loo=result["primary"]["changed_minus_stable_transfer_gap"]["leave_one_history_out"]
        self.assertEqual(next(v for v in loo if v["omitted"]==2)["mean"],-1/32)
        self.assertEqual(next(v for v in loo if v["omitted"]==1)["mean"],0)

    def test_rejected_source_memory_stays_assigned_and_has_labeled_secondary_subset(self):
        report=deepcopy(self.public);rows=deepcopy(self.rows)
        report["histories"][0]["write"]["accepted"]=False
        for row in rows:
            if row["cohort"]==1:row["memory_exposed"]=False
        _,pairs,_=derive(rows)
        outputs=describe(report,self.ledger,rows,pairs)
        strata=outputs["source-strata.json"]
        self.assertEqual(len(strata["groups"]),16)
        self.assertTrue(all(g["assigned"]==16 and g["independent_histories"]==4 for g in strata["groups"]))
        self.assertEqual(sum(g["assigned"] for g in strata["groups"]),256)
        secondary=strata["accepted_memory_only_secondary"]
        self.assertEqual(secondary["accepted_histories"],list(range(2,9)))
        self.assertTrue(all(v["histories"]==7 and v["pairs"]==28 for v in secondary["effects"]))
        self.assertEqual(outputs["trajectory-diagnostics.json"]["failed_deliveries"],0)
        self.assertEqual(len(outputs["openness-details.json"]["all_assigned"]),16)
        informed=informed_details(report)
        self.assertEqual(len(informed["changed_groups"]),8)
        self.assertTrue(all(g["assigned"]==16 and g["old_order_tasks"]==0 for g in informed["changed_groups"]))
        rows[0]["memory_exposed"]=not rows[0]["memory_exposed"]
        with self.assertRaises(ValueError):describe(report,self.ledger,rows,pairs)

    def test_structural_reply_violations_are_diagnosed_without_rescoring(self):
        report=deepcopy(self.public)
        episode=report["episodes"][0];episode["result"].update(exact=False,status="invalid_response")
        slot=f'formal-{episode["first_slot"]+len(episode["states"])-1:03d}'
        shapes={"rows":[{"slot":c["slot"],"normalized_reply":{"json_type":"dict","singleton_object_array":False}}
                        for c in self.ledger]}
        chosen=next(r for r in shapes["rows"] if r["slot"]==slot)
        chosen["normalized_reply"]={"json_type":"list","singleton_object_array":True}
        result=interface_details(report,shapes)
        self.assertEqual(result["categories"],{"singleton_object_array":1})
        self.assertFalse(episode["result"]["exact"])
        chosen["normalized_reply"]={"json_type":"not_json","singleton_object_array":False}
        chosen["native_message_shapes"]=[{"tool_name":"inspect_catalog"},{"tool_name":"execute"}]
        self.assertEqual(interface_details(report,shapes)["categories"],{"multiple_native_tool_messages":1})
        shapes["rows"].pop()
        with self.assertRaises(ValueError):interface_details(report,shapes)

    def test_altered_request_or_environment_price_is_rejected(self):
        bad=deepcopy(self.public)
        bad["episodes"][0]["states"][0]["payload_sha256"]="f"*64
        with self.assertRaises(ValueError):reconstruct(bad,self.plan,self.graphs,self.ledger)
        bad=deepcopy(self.public)
        bad["episodes"][0]["initial_content_sha256"]="f"*64
        with self.assertRaises(ValueError):reconstruct(bad,self.plan,self.graphs,self.ledger)
        bad=deepcopy(self.public)
        bad["episodes"][0]["result"]["charged_work"]+=1
        with self.assertRaises(ValueError):reconstruct(bad,self.plan,self.graphs,self.ledger)


if __name__=="__main__":unittest.main()
