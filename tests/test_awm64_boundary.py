from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import awm64_trial as trial
from rigidity_benchmark.awm64_boundary import fee_boundary, main_boundary
from tests.test_awm64 import sample


class BoundaryTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("f"*64)
        with TemporaryDirectory() as tmp:
            cls.reports = {k: trial.lane_run(Path(tmp), k, cls.plan[k], sample)
                           for k in ("main31", "fee")}

    def test_equal_after_removing_current_prices_or_volumes(self):
        stats = main_boundary(self.plan["main31"], self.reports["main31"], "main31")
        self.assertEqual(stats["price_pairs"], 512)
        self.assertEqual(stats["volume_quartets"], 256)

    def test_menu_shift_and_either_dispatch(self):
        stats = fee_boundary(self.plan["fee"], self.reports["fee"])
        self.assertEqual(stats["five_menu_groups"], 48)

    def test_changed_exposure_is_rejected(self):
        altered = deepcopy(self.reports["main31"])
        altered["histories"][0]["notes"]["procedure"] = None
        with self.assertRaises(ValueError):
            main_boundary(self.plan["main31"], altered, "main31")

    def test_changed_charge_or_receipt_is_rejected(self):
        altered = deepcopy(self.plan["fee"])
        altered[1]["sequence"][2]["fees"][0] += 1
        with self.assertRaises(ValueError):
            fee_boundary(altered, self.reports["fee"])
        report = deepcopy(self.reports["fee"])
        report["audit"][-1]["request_sha256"] = "0"*64
        with self.assertRaises(ValueError):
            fee_boundary(self.plan["fee"], report)
