"""Decision-free checks of the public table projection on scripted outcomes."""
import csv
from fractions import Fraction
from io import StringIO
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from research.paper.exchange_tables import ROOT, _signed_tail, build
from rigidity_benchmark.price46_aggregate import aggregate
from rigidity_benchmark.price46_trial import execute, scripted, summarize


class ReviewTables(TestCase):
    @classmethod
    def setUpClass(cls):
        plan = json.loads((ROOT/"plan.json").read_bytes())
        with TemporaryDirectory() as tmp:
            report = execute(Path(tmp), plan, scripted, workers=2)[0]
        cls.files = build(aggregate(summarize(plan, report)))

    def rows(self, filename):
        return list(csv.DictReader(StringIO(self.files[filename].decode())))

    def test_failure_is_no_price_estimate(self):
        rows = self.rows("comparisons.csv")
        self.assertEqual(45, len(rows))
        row = next(x for x in rows if x["width"] == "single" and x["left"] == "infeasible_history"
                   and x["right"] == "off")
        self.assertEqual(("0", "12", ""), (row["both"], row["left_losses"], row["price_delta_on_joint"]))

    def test_sign_and_price_are_distinct(self):
        row = self.rows("comparisons.csv")[0]
        self.assertEqual(("36", "432", "36"), (row["net"], row["price_delta_on_joint"], row["both"]))
        actions = self.rows("actions.csv")
        self.assertEqual(45, len(actions))
        for x in actions:
            self.assertEqual(int(x["submitted"])*7, int(x["paid_operations"]))
            self.assertEqual(int(x["n"]), sum(int(x[k]) for k in ("delivered", "rejected", "no_submission")))
            self.assertEqual(int(x["accepted_regret"]), int(x["anchor_regret"])+int(x["intermediate_regret"]))
        closed = next(x for x in actions if x["width"] == "single" and x["arm"] == "infeasible_history")
        self.assertEqual(("12", "0"), (closed["rejected"], closed["accepted_regret"]))
        self.assertGreater(int(closed["charged"]), 0)

    def test_prices_do_not_multiply_off_cases(self):
        rows = self.rows("persistence.csv")
        self.assertEqual(12, len(rows))
        for row in rows:
            self.assertEqual("6", row["n"])
            if row["group"] == "history":
                self.assertEqual("6", row["both"])
            elif row["original_fee"] == "22":
                self.assertEqual("6", row["stable_only"])
            else:
                self.assertEqual("6", row["changed_only"])

    def test_exact_for_all_small_sign_counts(self):
        for size in range(10):
            distribution = [sum(x) for x in product((-1, 1), repeat=size)]
            for pos in range(size+1):
                tail = sum(abs(x) >= abs(pos*2-size) for x in distribution)
                self.assertEqual(_signed_tail([pos, size-pos, 36-size]), Fraction(tail, len(distribution)))

    def test_missing_not_an_observation(self):
        with self.assertRaises(ValueError):
            build(aggregate(dict(comparisons=[])))

    def test_primary_domain(self):
        data = json.loads(self.files["contrast.json"])
        self.assertEqual(data["primary"], dict(width="multiple", regime="both", net=36, scenes=36))
        self.assertEqual("1/34359738368", data["test"]["two_sided"])
        for c in data["contrasts"]:
            self.assertEqual(c["net"], c["first_minus_off"]+c["off_minus_second"])
