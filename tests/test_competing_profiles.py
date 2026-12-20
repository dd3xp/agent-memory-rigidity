"""Try the attribution checks against fixed, unfinished and correctly adapting actions."""
from collections import Counter
from itertools import product
from unittest import TestCase

from rigidity_benchmark.competing_design import VIEWS
from rigidity_benchmark.competing_measures import CATEGORIES
from rigidity_benchmark.competing_paths import profile
from rigidity_benchmark.competing_score import contrast, randomization
from rigidity_benchmark.split_release import PAIRS


def example():
    rows, scenes = [], []
    names = {None: "no_product", 0: "accepted", 1: "west", 2: "east", 3: "both"}
    for i, (east, west) in enumerate(product(names, repeat=2)):
        scene = dict(block=i//4+1, width=i % 4 + 1, target=0, delta=contrast(0, east, west))
        for arm, actual in zip(VIEWS, (0, 0, east, west, 3), strict=True):
            commands = [] if actual is None else ["read a", "read b", " ".join(("compute", *PAIRS[actual])), "publish"]
            slot = f"slot-{i}-{arm}"
            scene[arm] = dict(slot=slot, product=names[actual], delivered=actual == 0)
            rows.append(dict(slot=slot, commands=commands,
                             outcome=dict(work=len(commands), path=list(commands), submitted=names[actual]
                                          if actual is not None else None)))
        scenes.append(scene)
    return rows, dict(scenes=scenes, registered=randomization(s["delta"] for s in scenes))


class Profiles(TestCase):
    def test_all_product_pairs(self):
        rows, stats = example()
        x = profile(rows, stats)
        self.assertEqual([x["both_published"], x["one_published"], x["neither_published"]], [16, 8, 1])
        self.assertEqual(x["net_if_single_signs_varied"], [-8, 8])
        self.assertEqual(x["net"], 0)
        ref = x["by_publication"]["two_fixed_path"]
        self.assertEqual([ref[k] for k in ("double_matches", "double_reversals", "matched_triples",
                                           "baseline_displaced", "baseline_triples")], [1]*5)
        self.assertCountEqual(Counter(s["east"] for s in x["cases"]), CATEGORIES)

    def test_same_work_different_prefix(self):
        rows, stats = example()
        row = next(r for r in rows if r["slot"] == "slot-17-west")
        row["commands"][:2] = ["read b", "read a"]
        x = profile(rows, stats)
        self.assertEqual(x["by_publication"]["two_other_paths"]["net"], 2)
        self.assertEqual(x["by_publication"]["two_fixed_path"]["net"], -2)
        self.assertEqual(x["by_baseline"]["accepted"]["baseline_triples"], 0)

    def test_tamper_or_missing(self):
        rows, stats = example()
        stats["scenes"][0]["delta"] = 1
        with self.assertRaises(ValueError):
            profile(rows, stats)
        rows, stats = example()
        stats["registered"]["net"] = -1
        with self.assertRaises(ValueError):
            profile(rows, stats)

    def test_no_eligible_panel(self):
        x = profile([], dict(scenes=[], registered=randomization([])))
        self.assertEqual(x["denominator"], 0)
        self.assertEqual(x["cases"], [])
