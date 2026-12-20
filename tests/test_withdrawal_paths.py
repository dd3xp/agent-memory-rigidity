"""Disjoint decision points and path costs, using actual tool dispatch."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from rigidity_benchmark.persistence_replay import project_ledger, projection
from rigidity_benchmark.runner import Reply, load, save
from rigidity_benchmark.withdrawal_design import SOURCE_CAP, prepare
from rigidity_benchmark.withdrawal_paths import breakdown, export
from rigidity_benchmark.withdrawal_policy import summarize
from rigidity_benchmark.withdrawal_trial import run
if __package__:
    from .test_withdrawal_trial import fallback, maximum_adapter, scripted_adapter
else:
    from test_withdrawal_trial import fallback, maximum_adapter, scripted_adapter


def skip_if_bare(req):
    """A simulated model may decline to act on the last turn without a reminder."""
    if (int(req.slot.split("-")[1]) > SOURCE_CAP and req.content.get("decisions_left") == 1
            and "saved_experience" not in req.content):
        return Reply(req.model, "invalid_tool", None)
    return maximum_adapter(req)


class PathTests(unittest.TestCase):
    def sample(self, adapter):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"study"
            prepare(root)
            result, _ = run(root, adapter, scripted=True)
        episodes = projection(result)["episodes"]
        rows, _ = summarize(episodes)
        return rows, episodes, breakdown(rows, episodes)

    def test_observable_rejection_and_rule_direction(self):
        rows, episodes, data = self.sample(maximum_adapter)
        a, b = data["changed"], data["stable"]
        self.assertEqual(a["gate_minus_always"]["net"], 56)
        self.assertEqual(a["gate_minus_once"]["opportunities"], 0)
        self.assertEqual(a["after_rejection"]["feasible"], 56)
        self.assertEqual(a["after_rejection"]["withdraw"]["route_by_order"], {"same/right": 56})
        self.assertEqual(a["after_rejection"]["keep"]["route_by_order"], {"same/wrong": 56})
        self.assertEqual(a["after_rejection"]["withdraw"]["delivered_excess_work"], 0)
        self.assertEqual(a["after_rejection"]["withdraw"]["additional_work"], 56*256)
        self.assertEqual(a["immediate_n"], 56)
        for group in ("menus", "block", "learned", "current", "final_order", "exposure_order"):
            self.assertEqual(sum(v["n"] for v in a[group].values()), 56)
        self.assertEqual(b["gate_minus_always"]["opportunities"], 0)
        self.assertEqual(b["gate_minus_once"]["opportunities"], 56)
        # Introduce an impossible difference on a shared path.
        corrupted = deepcopy(rows)
        first = next(x for x in corrupted if not x["changed"])
        first["gate"] = first["gate"] | dict(delivered=0)
        with self.assertRaises(ValueError):
            breakdown(corrupted, episodes)

    def test_no_operation_is_not_a_correction(self):
        _, _, data = self.sample(skip_if_bare)
        a, b = data["changed"], data["stable"]
        self.assertEqual(a["after_rejection"]["withdraw"]["first_order"], {"none": 56})
        self.assertEqual(a["gate_minus_always"]["net"], 0)
        self.assertEqual(a["after_rejection"]["withdraw"]["delivered"], 0)
        self.assertEqual(b["gate_minus_once"]["net"], 56)
        self.assertEqual(b["gate_minus_always"]["net"], 0)

    def test_early_and_absent_exposures(self):
        _, _, data = self.sample(scripted_adapter)
        self.assertEqual(data["changed"]["stages"], {"early_delivery": 56})
        _, _, fallback_data = self.sample(fallback)
        self.assertEqual(fallback_data["changed"]["stages"], {"unexposed": 21, "early_failure": 35})
        self.assertEqual(fallback_data["stable"]["immediate_n"], 35)

    def test_public_files_are_sufficient(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/"worlds"
            release = Path(tmp)/"public"
            output = Path(tmp)/"output"
            prepare(root)
            report, ledger = run(root, maximum_adapter, scripted=True)
            save(release/"result.json", projection(report))
            save(release/"model-decisions.json", project_ledger(ledger))
            save(release/"graphs.json", load(root/"design.json"))
            save(release/"cross-plan.json", load(root/"cross-plan.json"))
            self.assertEqual(export(release, output)["net"], 56)
            self.assertEqual(len(load(output/"assignments.json")), 112)
            self.assertEqual(load(output/"scores.json")["primary"]["n"], 56)
            self.assertEqual(load(output/"strata.json")["stable"]["gate"]["delivered"], 56)
