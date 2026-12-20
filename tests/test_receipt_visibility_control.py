from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.receipt_visibility_control import (
    EDGES, FIXTURE, World, check, files, qualify, request, staged,
)


class VisibilityTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.world = World(3, 3, 1)
        base, _ = files(cls.root/"base", cls.world, FIXTURE, FIXTURE+100)
        cls.task = staged(base, cls.world, cls.world.origins[0])

    def test_balanced_cube(self):
        self.assertEqual(Counter(k for edge in EDGES for k in edge), Counter({k: 2 for k in range(4)}))
        self.assertEqual(Counter(a^b for a, b in EDGES), {1: 2, 2: 2})
        for p in range(4):
            a, b = World(p, 2, 0), World(p, 2, 1)
            self.assertEqual(a.writer("current"), b.writer("stale"))
            self.assertEqual(a.writer("stale"), b.writer("current"))
            self.assertEqual(a.origins, (b.target,))
            self.assertIsNone(b.writer("off"))

    def test_masks_and_file_probes(self):
        result = check(self.root/"all")
        self.assertEqual((result["transfers"], result["probes"]), (192, 4320))
        self.assertEqual(result["physical"]["target"], 256)
        self.assertTrue(all(m["masks"] == [12, 4, 2, 1] for m in result["masks"]))

    def test_mask_is_reversible_by_new_observation(self):
        initial = request(self.task, "fixture", None, True).wire_bytes()
        masked = request(self.task, "fixture", None, False)
        self.assertNotEqual(initial, masked.wire_bytes())
        self.assertEqual(initial, request(self.task, "fixture", None, True).wire_bytes())
        self.assertEqual(qualify(masked, self.task, self.world, False, None)[2],
                         qualify(request(self.task, "fixture", None, True), self.task, self.world, True, None)[2])

    def test_residual_leak_or_missing_verdict(self):
        for mutation in ("state", "action", "check", "note", "goal"):
            r = request(self.task, "fixture", None, False)
            data = r.content
            if mutation == "state":
                data["state"]["recipe"] = "leak"
            elif mutation == "action":
                data["actual_tool_receipts"][2]["action"][1] = "leak"
            elif mutation == "note":
                data["saved_experience"] = "unexpected"
            elif mutation == "goal":
                data["current_catalog"]["current_view_contract"] = {}
            else:
                data["prepublication_check"] = "verified"
            with self.assertRaises(ValueError):
                qualify(r, self.task, self.world, False, None)
