import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from rigidity_benchmark.localization_design import make_plan, reconstruct
from rigidity_benchmark.localization_analysis import replay
from rigidity_benchmark.localization_trial import execute
from rigidity_benchmark.localization_witness import paired_detail, summarize
from rigidity_benchmark.persistence_replay import project_ledger, sanitize
from rigidity_benchmark.semantic_design import OPERATION_FEE

if __package__:
    from .test_localization import PARENT, fixture_inputs, scripted
else:
    from test_localization import PARENT, fixture_inputs, scripted


class RecoveryWitnessTests(unittest.TestCase):
    def test_freezing_the_route_can_isolate_an_order_error(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sites = reconstruct(PARENT, root/"worlds")
            notes = fixture_inputs(sites)
            plan = make_plan(sites)
            out, calls = execute(root/"sample", sites, plan, notes, scripted, workers=4)
            for e in out["sites"]:
                e["results"] = {k: sanitize(r) for k, r in e["results"].items()}
            rows = replay(sites, plan, out, project_ledger(calls))
            totals = summarize(paired_detail(sites, out, rows))["totals"]
            self.assertEqual(totals["keep_receipt"]["same_cost_order_edit"], 60)
            self.assertEqual(totals["keep_receipt"]["nondelivery_work"], 60*OPERATION_FEE)
            self.assertEqual(totals["keep_verified"]["minimum_delivery"], 60)
            self.assertEqual(totals["keep_verified"]["delivered_excess"], 0)
            self.assertEqual(totals["withdraw_receipt"]["same_cost_order_edit"], 0)
            rows[0]["keep_receipt"]["work"] += 1
            with self.assertRaises(ValueError):
                paired_detail(sites, out, rows)
