from collections import Counter
from copy import deepcopy
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import awm64_exposure as exposure
from rigidity_benchmark import awm64_trial as trial
from tests.test_awm64 import sample


class ExposureTest(TestCase):
    def test_full_permutations_condition_on_facts(self):
        # Enumerate six position orders independently on every split. Compute T
        # by squared centered totals per writer, without any pairwise products.
        sizes = [[1, 2, 1], [0, 2, 3], [1, 0, 0]]
        weights = [k for block in sizes for k in block if k in (1, 2)]
        t, r = Counter(), Counter()
        for arrangement in product(permutations(range(3)), repeat=len(weights)):
            orders = iter(arrangement)
            total = [0, 0, 0]
            stat = 0
            for block in sizes:
                chosen = [0, 0, 0]
                for n in block:
                    if n == 3:
                        selected = range(3)
                    elif n == 0:
                        selected = ()
                    else:
                        selected = next(orders)[:n]
                    for m in selected:
                        total[m] += 1
                        chosen[m] += 1
                spread = sum((3*x-sum(chosen))**2 for x in chosen)
                stat += spread//6 - sum(n in (1, 2) for n in block)
            t[stat] += 1
            r[max(total)-min(total)] += 1
        factor = 2**len(weights)
        a, b = exposure.distributions(sizes)
        self.assertEqual(t, {k: v*factor for k, v in a.items()})
        self.assertEqual(r, {k: v*factor for k, v in b.items()})

    def test_reference_extremes_and_identical_margins(self):
        outputs = exposure.examples()
        path = Path(__file__).resolve().parents[1] / "research/benchmark-results"
        data = (path / design.STUDY / "exposure-synthetic.json").read_bytes()
        self.assertEqual(outputs, json.loads(data))
        all_old = outputs["all_follow_without_disagreement"]
        same = outputs["equal_margins_repeated"]
        different = outputs["equal_margins_rotating"]
        once = outputs["only_one_split_per_writer"]
        self.assertEqual(all_old["split_jobs"], 0)
        self.assertFalse(all_old["coherence"]["varying"])
        self.assertEqual(same["old_counts"], different["old_counts"])
        self.assertEqual((same["coherence"]["statistic"], different["coherence"]["statistic"]), (54, -27))
        self.assertEqual(same["coherence"]["right"], f"1/{9**9}")
        self.assertEqual(same["omit_one_coherence"], [48, 54])
        self.assertEqual(different["coherence"]["right"], "1")
        self.assertEqual(once["spread"]["bonferroni"], "4/6561")
        self.assertEqual(once["omit_one_spread"], [8, 9])
        self.assertFalse(once["coherence"]["varying"])

    def test_support_and_reversal(self):
        one, two = (1, 0, 0), (0, 1, 1)
        result = exposure.summarize([[one, two, (0, 0, 0)]])
        self.assertEqual(result["coherence"]["statistic"], -2)
        self.assertEqual(result["informative_pairs"], 1)
        self.assertFalse(result["coherence"]["flagged"])
        self.assertEqual(result["coherence"]["smallest_right"], "2/3")
        for n in (1, 2):
            x = exposure.summarize([[one, one, one]]*n)
            self.assertEqual(x["coherence"]["flagged"], n == 2)
            self.assertEqual(x["coherence"]["right"], f"1/{9**n}")
        for invalid in ([[one]], [[one, one, (0, 0, 2)]], [[one, one, (0, 1, None)]]):
            with self.assertRaises(ValueError):
                exposure.summarize(invalid)

    def test_large_balanced_distribution_no_sampling(self):
        t, r = exposure.distributions([[1, 2, 1], [2, 1, 2]] * 16)
        self.assertEqual(sum(t.values()), 3**96)
        self.assertEqual(sum(r.values()), 3**96)
        self.assertEqual(sum(x*n for x, n in t.items()), 0)

    def test_synthetic_exposure_and_assignment_masks(self):
        groups = design.build("3"*64)["main31"]
        with TemporaryDirectory() as tmp:
            panel = trial.lane_run(Path(tmp), "main31", groups, sample)
        result = exposure.assess(groups, panel, unknown=[], unopened=[])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["observed_triplets"], 96)
        self.assertEqual(result["analysis"]["old_counts"], dict.fromkeys(exposure.METHODS, 96))
        self.assertEqual(result["analysis"]["spread"]["right"], "1")
        # The public scorer consumes authenticated data. Remove support here
        # only to check that its exposure filter operates at the writer level.
        masked = deepcopy(panel)
        masked["histories"][0]["notes"]["procedure"] = None
        self.assertEqual(exposure.assess(groups, masked, unknown=[], unopened=[])["eligible_jobs"], 93)
        for history in masked["histories"]:
            history["notes"]["procedure"] = None
        self.assertEqual(exposure.assess(groups, masked, unknown=[], unopened=[])["status"], "no_support")

        interrupted = dict(panel, rows=panel["rows"][:7])
        remainder = [r["slot"] for r in panel["rows"][7:]]
        partial = exposure.assess(groups, interrupted, unknown=remainder[:1], unopened=remainder[1:])
        self.assertEqual(partial["status"], "interrupted")
        self.assertIsNone(partial["analysis"])
        self.assertEqual(partial["unopened"], 1016)
        with self.assertRaises(ValueError):
            exposure.assess(groups, interrupted, unknown=[], unopened=remainder[1:])
        with self.assertRaises(ValueError):
            exposure.assess(groups, interrupted, unknown=remainder[:1], unopened=remainder)
