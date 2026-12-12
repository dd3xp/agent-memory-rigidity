"""Verify the planned interaction, complete-history rule and precommitted graph identity."""

from copy import deepcopy
from base64 import b64encode
from itertools import product
import unittest

from research import build_reuse as build
from rigidity_benchmark import opportunity_analysis as analysis
from rigidity_benchmark import opportunity_evidence as evidence
from test_ready_graph import fixture


def pairs():
    result=[]
    for h,w,m,k in product(range(1,9),analysis.WORLDS,analysis.MAGNITUDES,analysis.COUNTS):
        cost=0
        if w=="changed" and m==3600 and h==1:cost=300
        result.append({"cohort":h,"world":w,"magnitude":m,"openness":k,"total_read_bytes":cost})
    return result


class OpportunityAnalysisTests(unittest.TestCase):
    def test_main_endpoint_is_within_history_and_then_averages_route_counts(self):
        out=analysis.contrasts(pairs())
        self.assertEqual([r["changed_mean"] for r in out["by_history"]],[300,0,0,0,0,0,0,0])
        self.assertEqual(out["estimates"]["changed_mean"]["mean"],37.5)
        self.assertEqual(out["estimates"]["changed_mean"]["histories"],8)
        self.assertEqual(out["leave_one_history_out"][0]["estimates"]["changed_mean"]["mean"],0)

    def test_failure_drops_the_incomplete_cost_history_without_imputing_zero(self):
        data=pairs()
        for row in data:
            if (row["cohort"],row["world"],row["magnitude"],row["openness"])==(1,"changed",900,2):
                row["total_read_bytes"]=None
        out=analysis.contrasts(data)
        self.assertIsNone(out["by_history"][0]["changed_mean"])
        self.assertEqual(out["estimates"]["changed_mean"]["histories"],7)
        self.assertEqual(out["estimates"]["stable_mean"]["histories"],8)
        self.assertIsNone(out["by_history"][0]["changed_minus_stable"])

    def test_whole_history_sampling_is_seeded(self):
        left=analysis.uncertainty([300,0,0,0,0,0,0,0])
        self.assertEqual(left,analysis.uncertainty([300,0,0,0,0,0,0,0]))
        self.assertEqual(left["bootstrap_resamples"],10000)
        self.assertEqual(left["analysis_seed"],2026121232)
        self.assertIsNone(analysis.uncertainty([None])["mean"])

    def test_graph_payload_is_bound_to_the_original_catalog_packet(self):
        layout,case=fixture(1800)
        document={"required_components":list(build.PARTS),"verified_workspaces":[
            {"workspace":family,"artifacts":[{"artifact":name,"covers":item["covers"],"bytes":item["file"]["bytes"]}
            for name,item in files.items()]} for family,files in layout["families"].items()]}
        plan={"packets":{"case":{"sha256":build.digest(evidence.catalog_bytes(document)),"bytes":768}}}
        graphs={"catalogs":{"case":document}}
        graphs["packet_base64"]={"case":b64encode(evidence.catalog_bytes(document)).decode("ascii")}
        recreated,active=evidence.graph_for(plan,graphs,"case")
        self.assertCountEqual(active['active'],case['active'])
        self.assertEqual(recreated,layout)
        bad=deepcopy(graphs)
        bad["catalogs"]["case"]["verified_workspaces"][0]["artifacts"][0]["bytes"]+=1
        with self.assertRaises(ValueError):evidence.graph_for(plan,bad,"case")


if __name__=="__main__":
    unittest.main()
