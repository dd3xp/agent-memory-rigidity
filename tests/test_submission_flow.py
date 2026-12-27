"""Disjoint roles and arithmetic checks for the shared v32/v33 files."""

import unittest
from unittest.mock import patch

from rigidity_benchmark import submission_flow as flow


def synthetic(seq):
    return [(n, 0, tuple(flow.Result(x, 100 if x == "T" else 40, False, "x", False, 1)
                         for x in row)) for n, row in enumerate(seq)]


class SubmissionFlowTest(unittest.TestCase):
    def test_cancellations_have_distinct_explanations(self):
        restored = flow.summarize(synthetic(["TJTT"]))
        blocked = flow.summarize(synthetic(["TJNN"]))
        decline = flow.summarize(synthetic(["TJJJ"]))
        for outcome in (restored, blocked, decline):
            self.assertEqual(outcome["contrasts"]["J"]["reduction"]["net"], 1)
            self.assertEqual(outcome["subsets"]["ABTJ"]["n"], 1)
        self.assertEqual(restored["subsets"]["ABTJ"]["other_context"]["T"]["T"], 1)
        self.assertEqual(blocked["subsets"]["ABTJ"]["other_context"]["N"]["N"], 1)
        self.assertEqual(decline["contrasts"]["J"]["control_change"]["net"], 1)
        self.assertEqual(decline["contrasts"]["J"]["note_change"]["net"], 0)

    def test_reverse_changes_and_double_difference(self):
        x = flow.summarize(synthetic(["TJTT", "TTTJ", "TJJT", "JTTJ"]))
        p = x["contrasts"]["J"]["reduction"]
        self.assertEqual((p["net"], p["increases"], p["decreases"]), (0, 3, 3))
        self.assertEqual(x["subsets"]["ABJT"]["other_context"]["T"]["J"], 1)
        self.assertEqual(x["subsets"]["CDJT"]["other_context"]["T"]["J"], 1)
        self.assertEqual(x["arms"]["B"]["paid"], 280)

    def test_disjoint_and_order_invariant(self):
        rows = synthetic(["TTTJ", "NJJN", "NTOT", "TNNN", "JOTN"])
        self.assertEqual(flow.summarize(rows), flow.summarize(rows[::-1]))
        with self.assertRaises(ValueError):
            flow.index([{"slot": "x"}, {"slot": "x"}])

    def test_status_and_work_survive_failures(self):
        out = flow.counts([flow.Result("N", 0, False, "invalid", False, 0),
                           flow.Result("N", 0, False, "rejected", True, 1),
                           flow.Result("O", 150, False, "rejected", False, 3)])
        self.assertEqual((out["failed_work"], out["first_rejections"]), (150, 1))
        self.assertEqual(out["absent_status"], dict(invalid=1, rejected=1))
        self.assertEqual(out["total"], 150 + 3*flow.SUNK)
        self.assertEqual(out["delivered_work"], 0)

    def test_hidden_margins_and_shared_baseline_once(self):
        x = flow.derive()
        self.assertEqual(x, flow.load(flow.SPEC.with_name("summary.json")))
        self.assertEqual(x["unique"]["n"], 224)
        self.assertEqual(x["unique"]["total"], x["unique"]["paid"]+224*flow.SUNK)
        for k in flow.STATES:
            n = sum(v["by_product"][k] for role in flow.ROLES for v in x[role]["arms"].values())
            self.assertEqual(n-x["stale"]["arms"]["A"]["by_product"][k], x["unique"]["by_product"][k])
        reduced = x["stale"]["contrasts"]["J"]
        self.assertEqual([reduced[k]["net"] for k in ("earlier", "later", "note_change", "control_change")],
                         [14, 2, 8, 4])
        self.assertEqual(x["stale"]["subsets"]["ABTJ"]["other_context"]["T"]["J"], 1)
        self.assertEqual(x["stale"]["subsets"]["CDTJ"]["other_context"]["T"]["J"], 1)

    def test_reject_changed_direction_and_writer_before_join(self):
        original = flow.load
        for field in ("writer", "side", "menu_seed", "visible"):
            def alter(path):
                data = original(path)
                if path.name == "plan.json" and path.parent.name == flow.new.STUDY:
                    r = data["schedule"][0]["sequence"][0]
                    r[field] = r[field] ^ 1
                return data
            with patch.object(flow, "load", alter), self.assertRaises(ValueError):
                flow.derive()

    def test_ambiguous_pair_and_wrong_receipt_rejected(self):
        original = flow.load
        def alter(path):
            data = original(path)
            if path.name == "paths.json":
                for item in data.values():
                    item["work"] += 1
            return data
        with patch.object(flow, "load", alter), self.assertRaises(ValueError):
            flow.derive()
        with self.assertRaises(ValueError):
            flow.match({}, {}, {})
