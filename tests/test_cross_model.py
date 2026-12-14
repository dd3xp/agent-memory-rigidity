from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
import json
import unittest

from rigidity_benchmark.cross_model import (
    prepare,open_design,run,scripted_adapter,public_report,allowed_slots,learn,
    source_model,execute,prompt,COHORTS)
from rigidity_benchmark.native_requests import NativeRequest
from rigidity_benchmark.semantic_task import SemanticTask
from rigidity_benchmark.typed_tools import dispatch
from rigidity_benchmark.runner import Reply


class CrossModelTests(unittest.TestCase):
    def test_full_grid_owns_16_learning_8_writes_and_256_matched_evaluations(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"suite";plan=prepare(root)
            report,audit=run(root,scripted_adapter,scripted=True)
            self.assertEqual(len(allowed_slots(plan)),824)
            self.assertEqual(len(report["episodes"]),256)
            self.assertEqual(sum(e["result"]["exact"] for e in report["episodes"]),256)
            self.assertEqual(sum(h["write"]["accepted"] for h in report["histories"]),8)
            self.assertEqual(report["physical_model_requests"],0)
            self.assertEqual(report["exposure_checks"],{
                "world_identical_native_request_pairs":128,
                "reader_and_world_identical_content_groups":64})
            self.assertEqual(len({c["slot"] for c in audit}),len(audit))
            for c in audit:
                expected=allowed_slots(plan)[c["slot"]]
                self.assertTrue(all(c[k]==v for k,v in expected.items()))
            public=public_report(report)
            self.assertTrue(all("memory" not in h and "facts" not in h for h in public["histories"]))
            self.assertTrue(all("observed_packet" not in t and "catalog" not in t
                                for e in public["episodes"] for t in e["result"]["trace"]))

    def test_inspection_tool_executes_only_query_and_retains_extra_tail_count(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"suite";prepare(root);design,_=open_design(root)
            case=design["evaluation"][0];task=SemanticTask(root,design["layouts"][case["layout"]],case)
            feedback=dispatch(task,{"tool":"inspect_catalog","actions":[["read","source/base"]]})
            self.assertEqual(feedback["unexecuted_extra_actions"],1)
            self.assertEqual(task.catalog_bytes,768)
            self.assertEqual(task.artifact_bytes,0)
            self.assertEqual(task.actions_used,1)
            self.assertIsNone(task.workspace)
            self.assertEqual(dispatch(task,{"tool":"execute","actions":[["inspect_catalog"]]}),
                             {"status":"inspection_requires_own_tool"})
            self.assertEqual(task.actions_used,1)

    def test_invalid_source_outcome_and_memory_are_preserved_without_selection(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"suite";prepare(root);design,_=open_design(root)
            def bad(req):
                if req.slot=="formal-001":return Reply(req.model,"completed","broken")
                if req.slot=="formal-007":return Reply(req.model,"completed",json.dumps({"workflow":"word "*161}))
                return scripted_adapter(req)
            h=learn(root,design,1,bad)
            self.assertFalse(h["outcomes"][0]["result"]["exact"])
            self.assertEqual(len(h["facts"]),2)
            self.assertFalse(h["write"]["accepted"])
            self.assertIsNone(h["memory"])
            self.assertEqual(h["audit"][-1]["phase"],"memory")

    def test_changed_closed_task_rematerializes_without_rereading(self):
        with TemporaryDirectory() as d:
            root=Path(d)/"suite";prepare(root);design,_=open_design(root)
            case=next(c for c in design["evaluation"] if c["world"]=="changed" and c["openness"]==1)
            def policy(req):
                c=req.content
                if "current_catalog" not in c:return scripted_adapter(req)
                state=c["state"]
                order="select_then_replay" if state["recipe"] else "replay_then_select"
                actions=[] if state["recipe"] else [["read","source/base"],["read","source/events"]]
                return Reply(req.model,"completed",json.dumps({"tool":"execute","actions":actions+[["materialize",order],["publish"]]}))
            row,_=execute(root,design["layouts"][case["layout"]],case,[],None,"gpt-6-luna",57,policy)
            self.assertTrue(row["result"]["exact"])
            self.assertEqual(row["informed"]["future_regret_work"],256)
            self.assertEqual(row["informed"]["informed_old_order_attempts"],1)
            self.assertEqual(row["states"][-1]["minimum"]["additional_work"],256)
            self.assertEqual(row["result"]["artifact_bytes"],8192)

    def test_native_models_have_exact_payload_commitments_and_no_shared_fallback(self):
        for model in ("gemini-3.1-flash-lite","gemini-3.5-flash-lite","gpt-6-luna"):
            req=NativeRequest("formal-001",model,{"same":"content"})
            body=json.loads(req.wire_bytes())
            self.assertNotEqual(req.sha256,req.payload_sha256)
            if req.kind=="google":
                self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"],"HIGH")
                self.assertEqual(body["generationConfig"]["maxOutputTokens"],8192)
            else:self.assertEqual(body["max_output_tokens"],8192)
        with self.assertRaises(ValueError):
            NativeRequest("formal-001","unknown-model",{}).wire_bytes()


if __name__=="__main__":unittest.main()
