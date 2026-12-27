"""Offline audits of published margins on fabricated decisions only."""

from copy import deepcopy
from itertools import product
from pathlib import Path
from random import Random
import runpy
from tempfile import TemporaryDirectory
from unittest import TestCase

from rigidity_benchmark import breadth54_bills as bills, breadth54_design as design
from rigidity_benchmark import breadth54_score as scores, breadth54_trial as trial

ROOT = Path(__file__).resolve().parents[1]
CHECK = runpy.run_path(str(ROOT/"research"/"benchmark-results"/design.STUDY/"check_tables.py"))["check"]


def tabulate(plan, report):
    return dict(**scores.summarize(plan, report), billing=bills.matched_bills(plan, report))


class AggregateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design.build("b1"*32)
        with TemporaryDirectory() as tmp:
            cls.report, _ = trial.execute(Path(tmp)/"suite", cls.plan, trial.scripted, [1, 0]*30)
        cls.margins = tabulate(cls.plan, cls.report)

    def test_synthetic_baseline(self):
        self.assertEqual(CHECK(self.margins)["slope_numerator"], 0)
        self.assertEqual(CHECK(self.margins)["pairs"], 60)

    def test_check_opposite_or_missing_selected_combinations(self):
        def choose(item):
            return dict(choices={k: x[0] for k, x in zip(keys, item, strict=True)}, status="submitted",
                        cost=sum(x[2] for x in item), error=sum(x[1] for x in item),
                        accepted=abs(sum(x[1] for x in item)) <= limit)

        rand = Random(604)
        report = deepcopy(self.report)
        for row in report["rows"]:
            spec = design.job(self.plan["schedule"][row["owner"]-1], row)
            limit = spec["max_abs_error"]
            keys = list(spec["options"])
            candidates = list(product(*(spec["options"][k] for k in keys)))
            if rand.random() < 0.85:
                candidates = [p for p in candidates if abs(sum(v[1] for v in p)) <= limit]
            row["outcome"] = choose(rand.choice(candidates))
        result = tabulate(self.plan, report)
        self.assertEqual(CHECK(result)["pairs"], 60)
        self.assertGreater(sum(x["facts"]["rejected"] for x in result["cells"]), 0)
        self.assertGreater(sum(x["procedure"]["above_ten"] for x in result["cells"]), 0)

    def test_reject_price_or_count_corruption(self):
        for branch, field in [("cells", "joint"), ("cells", "paid_gap"), ("open_totals", "n")]:
            obj = deepcopy(self.margins)
            obj[branch][0][field] += 1
            with self.assertRaises(ValueError):
                CHECK(obj)

    def test_reject_switched_coefficient_or_outcome(self):
        for key in ("positive", "numerator", "denominator"):
            obj = deepcopy(self.margins)
            obj["trends"][0]["split_minus_flat"][key] += 1
            with self.assertRaises(ValueError):
                CHECK(obj)
        obj = deepcopy(self.margins)
        obj["directional"] = not obj["directional"]
        with self.assertRaises(ValueError):
            CHECK(obj)

    def test_reject_relabelled_difference(self):
        obj = deepcopy(self.margins)
        next(x for x in obj["cells"] if x["changed"] and x["width"] == 110)["procedure"]["old_vs_cheaper"] -= 1
        with self.assertRaises(ValueError):
            CHECK(obj)

    def test_no_model_or_private_input_required(self):
        obj = deepcopy(self.margins)
        obj["billing"][0]["price_gaps"][0][1] += 3
        with self.assertRaises(ValueError):
            CHECK(obj)
        obj = deepcopy(self.margins)
        obj["billing"][1]["decomposition"]["twice_repricing"] += 1
        with self.assertRaises(ValueError):
            CHECK(obj)

    def test_minimum_rejected_prices_on_all_frozen_menus(self):
        import json

        plan = json.loads((ROOT/"research"/"benchmark-results"/design.STUDY/"plan.json").read_bytes())
        for g in plan["schedule"]:
            for width, changed, split in design.CELLS:
                spec = design.job(g, dict(width=width, changed=changed, split=split))
                failures = [sum(x[2] for x in t) for t in product(*spec["options"].values())
                            if abs(sum(x[1] for x in t)) > spec["max_abs_error"]]
                self.assertEqual((min(failures), max(failures)), (13 if changed else 12, 26))

    def test_stable_rejection_can_cost_twelve(self):
        report = deepcopy(self.report)
        for x in report["rows"]:
            if not x["changed"] and x["arm"] == "facts":
                job = design.job(self.plan["schedule"][x["owner"]-1], x)
                opts = job["options"]
                t = next(p for p in product(*opts.values()) if sum(i[2] for i in p) == 12
                         and abs(sum(i[1] for i in p)) > job["max_abs_error"])
                x["outcome"] = dict(status="submitted", accepted=False, error=sum(i[1] for i in t),
                                    choices={k: i[0] for k, i in zip(opts, t, strict=True)}, cost=12)
        out = tabulate(self.plan, report)
        self.assertEqual(CHECK(out)["pairs"], 60)
        next(r for r in out["cells"] if not r["changed"])["facts"]["failure_work"] -= 1
        with self.assertRaises(ValueError):
            CHECK(out)
