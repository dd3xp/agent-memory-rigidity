"""Offline validation of the linked-choice diagnostic and its constructive bounds."""

from collections import Counter
from copy import deepcopy
from itertools import product
import unittest

from rigidity_benchmark import reversal63_design as d
from rigidity_benchmark import reversal63_history as history
from rigidity_benchmark import reversal63_score as main
from rigidity_benchmark import reversal63_trial as trial


def matching(n, a, b, same):
    # The first a places satisfy the first event. Match the second from either end.
    return [(int(i < a), int(i < b if same else i >= n-b)) for i in range(n)]


def loss_of_linkage():
    cases = 0
    for n in range(9):
        for a, b in product(range(n+1), repeat=2):
            low, high = [history.identified(matching(n, a, b, same)) for same in (False, True)]
            if low["linked"] != low["lower"] or high["linked"] != high["upper"]:
                raise ValueError("Bounds not attainable")
            cases += 1
    return cases


def witness(linked, label):
    """Identical price-specific arm-pair tables, different joins."""
    order = history.PRICES if label == "review" else history.PRICES[::-1]
    other = "bundle" if label == "review" else "review"
    margins = {k: Counter() for k in order}
    rows = []
    for left, right in matching(8, 4, 4, linked):
        tasks = {}
        for k, price in enumerate(order):
            services = (label, label) if left else (other, other)
            if k:
                services = (other, label) if right else (other, other)
            margins[price]["/".join(services)] += 1
            for arm, service in zip(d.ARMS, services, strict=True):
                t = (22, 4 if price == "low" else 8, 2)
                o = main.trace({}, dict(rate=22, price=price), service, [0, int(service == "review")])
                tasks[price, arm] = history.valuation(o, t)
        rows.append((True, tasks))
    return margins, history.patterns(rows, label)["adaptive_to_assigned"]


def synthetic():
    margins, a = witness(True, "bundle")
    second, b = witness(False, "bundle")
    if margins != second or (a["linked"], b["linked"]) != (4, 0):
        raise ValueError("Expected identical margins, distinct linked policies")
    return dict(synthetic_only=True, model_calls=0, bounds_cases=loss_of_linkage(),
                paired_margins=margins, linked_high=a, linked_low=b)


class LinkedHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("75"*32)
        cls.report = trial.example(cls.plan)[0]

    def evaluate(self, report):
        return history.check(self.plan, report, main.summarize(self.plan, report))["by_practice"]

    def test_all_sizes(self):
        self.assertEqual(synthetic()["bounds_cases"], 285)
        for args in ((0, 1, 1), (9, True, 2), (-1, 0, 0)):
            with self.assertRaises(ValueError):
                history.bounds(*args)

    def test_same_margins_do_not_identify_policies(self):
        for label in d.LABELS:
            a, b = [witness(bit, label) for bit in (True, False)]
            self.assertEqual(a[0], b[0])
            self.assertEqual((a[1]["linked"], b[1]["linked"]), (4, 0))

    def test_full_carryover_and_prices(self):
        for label, sample in self.evaluate(self.report).items():
            h = sample["choices"]
            self.assertEqual(h["adaptive_to_assigned"]["linked"], 8)
            self.assertEqual(h["repeated_in_training"]["conflict_dearer"], 8)
            self.assertEqual(h["repeated_in_training"]["sum_difference"], 32)
            self.assertEqual(h["cheaper_then_dearer"]["linked"], 0)
            target = "low" if label == "bundle" else "high"
            self.assertEqual(sample["bills"][target]["locked_in"], 8)
            self.assertEqual(sample["bills"][target]["avoidable_at_dispatch"], 0)

    def test_training_noncompliance_stays_in_analysis(self):
        x = deepcopy(self.report)
        first = x["histories"][0]
        first["practice"][0] = main.trace(dict(label="review"), dict(rate=46), "bundle", [0, 0])
        h = self.evaluate(x)["review"]["choices"]
        self.assertEqual(h["adaptive_to_assigned"]["linked"], 8)
        self.assertEqual(h["repeated_in_training"]["actions"], 7)

    def test_one_missing_dispatch(self):
        x = deepcopy(self.report)
        x["rows"][0]["outcome"] = main.trace({}, dict(rate=22, price="low"), "review")
        sample = self.evaluate(x)["review"]
        self.assertEqual(sample["bills"]["low"]["joint"], 7)
        self.assertEqual(sample["choices"]["observed_services"], 8)
        self.assertEqual(sample["choices"]["observed_bills"], 7)

    def test_one_missing_service(self):
        x = deepcopy(self.report)
        x["rows"][0]["outcome"] = main.trace({}, dict(rate=22, price="low"))
        h = self.evaluate(x)["review"]["choices"]
        self.assertEqual(h["arms"]["facts"]["missing"], 1)
        self.assertEqual(h["arms"]["procedure"]["both_assigned"], 8)
        self.assertEqual(h["observed_services"], 7)

    def test_missing_all_notes(self):
        x = deepcopy(self.report)
        for h, e in zip(x["histories"], x["enrollment"], strict=True):
            h["note"] = None
            e["admitted"] = False
        x["rows"] = []
        for group in self.evaluate(x).values():
            self.assertEqual(group["choices"]["missing_services"], 8)
            self.assertEqual(group["bills"]["high"]["joint"], 0)

    def test_inefficient_delivery_flips_bill(self):
        x = deepcopy(self.report)
        x["rows"][0]["outcome"] = main.trace({}, dict(rate=22, price="low"), "review", [0, 0])
        x["rows"][1]["outcome"] = main.trace({}, dict(rate=22, price="low"), "review", [2, 0])
        bill = self.evaluate(x)["review"]["bills"]["low"]
        self.assertEqual(bill["locked_in"], 0)
        self.assertEqual(bill["avoidable_at_dispatch"], 1)
        self.assertEqual(bill["final_choice_loss"]["procedure"]["units"], 16)

    def test_foregone_savings_reconstructed_from_tariffs(self):
        for fees in ((46, 1, 3), (46, 3, 1), (42, 1, 3), (42, 3, 1), (22, 4, 2), (22, 8, 2)):
            graph = history.charges(*fees)
            self.assertEqual([len(v) for v in graph.values()], [64, 8])
            for service, branch in graph.items():
                for path, cost in branch.items():
                    self.assertEqual(d.Tariff(*fees).invoice(service, path), cost)

    def test_tampering(self):
        scores = main.summarize(self.plan, self.report)
        for key in ("cost_change", "service_change", "dispatch_change"):
            fake = deepcopy(scores)
            fake["cells"]["high"]["bundle"]["paired"][key] += 4
            with self.assertRaises(ValueError):
                history.check(self.plan, self.report, fake)
        x = deepcopy(self.report)
        x["rows"][0]["outcome"]["paid"] += 1
        with self.assertRaises(ValueError):
            history.check(self.plan, x, scores)
        with self.assertRaises(ValueError):
            history.valuation(dict(service="bundle", routes=[0, 1]), (22, 4, 2))

    def test_all_policies_and_inversions(self):
        rows = []
        for a, b in product(history.POLICY, repeat=2):
            tasks = {}
            for arm, pair in zip(d.ARMS, (a, b), strict=True):
                for price, bit in zip(history.PRICES, pair, strict=True):
                    service = "review" if bit else "bundle"
                    tasks[price, arm] = dict(action=service, bill=history.charges(
                        22, 4 if price == "low" else 8, 2)[service][0, bit])
            rows.append((False, tasks))
        h = history.patterns(rows, "review")
        self.assertTrue(all(n == 1 for v in h["transitions"].values() for n in v.values()))
        self.assertEqual(h["adaptive_to_assigned"]["linked"], 1)
        self.assertEqual(h["cheaper_then_dearer"]["linked"], h["dearer_then_cheaper"])
        self.assertEqual(h["dearer_then_cheaper"], 1)
