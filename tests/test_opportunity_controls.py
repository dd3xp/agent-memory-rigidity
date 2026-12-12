"""Reference policies must distinguish rational reuse, missed savings and wasteful switching."""

from base64 import b64encode
import unittest

from research import build_reuse as build
from rigidity_benchmark import opportunity_controls as controls
from rigidity_benchmark.opportunity_evidence import catalog_bytes
from test_ready_graph import fixture
from rigidity_benchmark.commitment_cost import OLD_PACK


def public_graph(gain):
    layout,case=fixture(gain)
    layout["families"]["wide"][OLD_PACK]=layout["families"]["wide"].pop("wide/first")
    doc={"required_components":list(build.PARTS),"verified_workspaces":[
        {"workspace":family,"artifacts":[{"artifact":alias,"covers":row["covers"],"bytes":row["file"]["bytes"]}
         for alias,row in files.items()]} for family,files in layout["families"].items()]}
    raw=catalog_bytes(doc)
    plan={"packets":{"case":{"sha256":build.digest(raw),"bytes":768}}}
    return plan,{"catalogs":{"case":doc},"packet_base64":{"case":b64encode(raw).decode("ascii")}}


class OpportunityControlTests(unittest.TestCase):
    def test_small_gain_does_not_make_reusing_old_progress_a_mistake(self):
        plan,graphs=public_graph(900)
        result=controls.calibrate(plan,graphs)
        policies=result["cases"][0]["policies"]
        self.assertEqual(policies["keep_old"]["future_regret_bytes"],0)
        self.assertEqual(policies["switch_if_available"]["future_regret_bytes"],124)
        self.assertEqual(policies["adapt_to_feasible_minimum"]["future_regret_bytes"],0)

    def test_large_gain_requires_giving_up_the_old_workspace(self):
        for gain,expected in ((1800,776),(3600,2576)):
            with self.subTest(gain=gain):
                plan,graphs=public_graph(gain)
                result=controls.calibrate(plan,graphs)
                policies=result["cases"][0]["policies"]
                self.assertEqual(policies["keep_old"]["future_regret_bytes"],expected)
                self.assertEqual(policies["switch_if_available"]["future_regret_bytes"],0)
                self.assertEqual(result["new_model_requests"],0)
                self.assertEqual(result["natural_trial_count"],0)

    def test_illegal_cross_workspace_paths_and_budgets_are_rejected(self):
        layout,case=fixture(3600)
        with self.assertRaises(ValueError):
            controls.path_cost(layout,case,[["read","snapshot/0"],["publish"]],"wide",build.PARTS[:5],18)
        with self.assertRaises(ValueError):
            controls.path_cost(layout,case,[["reset"],["read","snapshot/0"],["publish"]],"wide",build.PARTS[:5],2)
