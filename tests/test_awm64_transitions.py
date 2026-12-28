from copy import deepcopy
from pathlib import Path
import tempfile
from unittest import TestCase

from rigidity_benchmark.awm64_design import ARMS, build
from rigidity_benchmark.awm64_trial import lane_run
from rigidity_benchmark.awm64_transitions import distribution, price_response, signature, summarize
from tests.test_awm64 import sample


class ResponseTests(TestCase):
    def test_requires_common_baseline_and_keeps_reverse(self):
        old = ("old", "old")
        self.assertEqual(signature(old, ("alternative", "old")), "harm")
        self.assertEqual(signature(old, ("old", "alternative")), "benefit")
        for different in ("alternative", "other", "miss"):
            self.assertEqual(signature(("old", different), ("alternative", "old")), "outside")
        self.assertEqual(signature(old, ("miss", "old")), "miss")
        self.assertEqual(signature(old, ("other", "old")), "other")
        self.assertEqual(distribution([])["total"], 0)

    def test_three_methods_share_comparator(self):
        stable = dict.fromkeys(ARMS, "old")
        changed = dict(stable, facts="alternative", awm_lm="alternative")
        records = [(stable, changed), (stable, dict(changed, procedure="other")),
                   (stable, dict(changed, awm_rule="miss")), (stable, stable)]
        result = summarize(records)
        self.assertEqual(result["patterns"], {"101": 1, "miss": 1, "other": 1})
        self.assertEqual(result["compared"]["awm_lm"]["both_adjust"], 3)
        self.assertEqual(result["compared"]["awm_rule"]["both_repeat"], 1)

    def test_all_prices_and_history_filter(self):
        groups = build("1" * 64)["main31"]
        with tempfile.TemporaryDirectory() as tmp:
            report = lane_run(Path(tmp), "main31", groups, sample)
        result = price_response(groups, report)
        for case in result.values():
            self.assertEqual(set(case), {"2", "8", "16"})
            for summary in case.values():
                self.assertEqual(summary["patterns"], {"111": 32})
        changed = deepcopy(report)
        changed["histories"][0]["notes"]["awm_lm"] = None
        filtered = price_response(groups, changed)
        self.assertEqual(filtered["assigned"], result["assigned"])
        item = filtered["both_practices_and_all_memories"]["8"]["compared"]["procedure"]
        self.assertEqual(item["total"], 31)
