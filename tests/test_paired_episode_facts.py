"""No live model fixture for the historical-fact comparison."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark.compvis32_check import scripted
from rigidity_benchmark.compvis32_design import plan
from rigidity_benchmark.compvis32_trial import execute, prepare
from rigidity_benchmark.paired_episode_facts import check, paired_facts


class PairedEpisodes(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = plan()
        with TemporaryDirectory() as td:
            root = Path(td)
            raw, _ = execute(root/"scripted", cls.plan, scripted, workers=4)
            cls.histories = raw["histories"]
            _, cls.requests, _ = prepare(root/"rebuilt", cls.plan, cls.histories)
        slots = cls.plan["schedule"][0]["sequence"][:6]
        cls.group = {(r["arm"], r["visible"]): r for r in slots}

    def test_every_scene(self):
        result = check(self.plan, self.histories, self.requests)
        self.assertEqual(result, dict(offline=True, model_calls=0, panels=4, worlds=32,
                                      stale_pairs=32, current_pairs=32, native_packets=128))
        with self.assertRaises(ValueError):
            check(self.plan, self.histories, dict(list(self.requests.items())[1:]))

    def test_reject_visible_mismatch_or_wrong_source(self):
        item = self.group["stale", False]
        writer = self.histories[item["writer"]-1]
        src = item["incumbent"] ^ 3
        off = self.requests[self.group["off", False]["slot"]]
        shown = self.requests[self.group["off", True]["slot"]]
        note = self.requests[item["slot"]]
        base, full = paired_facts(off, note, writer, src)
        self.assertEqual(full.content["historical_facts"], writer["facts"])
        self.assertEqual(base.content["historical_facts"], writer["facts"])
        self.assertFalse(off.content["historical_facts"])
        self.assertNotIn("saved_experience", base.content)
        self.assertEqual(full.content["saved_experience"], writer["note"])
        corrupted = deepcopy(writer)
        corrupted["note"] += "!"
        for control, history, goal in ((shown, writer, src), (off, writer, src ^ 3), (off, corrupted, src)):
            with self.assertRaises(ValueError):
                paired_facts(control, note, history, goal)
