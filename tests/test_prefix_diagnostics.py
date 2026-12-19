from copy import deepcopy
from pathlib import Path
import unittest

from rigidity_benchmark.prefix_diagnostics import analyze, same_prefix
from rigidity_benchmark.runner import load

RESULTS = Path(__file__).resolve().parents[1] / "research/benchmark-results"
PILOT = RESULTS / "release-v7-matched-route"


class PublishedPrefixTests(unittest.TestCase):
    def test_public_projection_reproducible(self):
        for folder, version in ((RESULTS / "release-v6-native-order", "v6"), (PILOT, "v7")):
            data = analyze(folder)
            self.assertEqual(data, load(PILOT / "analysis" / f"prefix-{version}.json"))
            self.assertEqual(sum(g["assigned"] for g in data["groups"].values()) * 2,
                             len(load(folder / "cross-plan.json")["schedule"]))

    def test_changed_receipt_or_different_menu_cannot_match(self):
        pairs = analyze(PILOT)["groups"]["origin/changed/raw"]["pairs"]
        by_slot = {e["first_slot"]: e for e in load(PILOT / "result.json")["episodes"]}
        f, p = (by_slot[pairs[0][arm]["first_slot"]] for arm in ("facts", "procedure"))
        self.assertTrue(same_prefix(f, p))
        changed = deepcopy(p)
        changed["result"]["trace"][2]["artifact_sha256"] = "different"
        self.assertFalse(same_prefix(f, changed))
        with self.assertRaises(ValueError):
            same_prefix(f, p | {"menu": "ready"})
