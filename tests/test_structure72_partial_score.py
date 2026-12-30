"""Synthetic data for the one interrupted route panel. Never open live data."""
import importlib.util
from pathlib import Path
import unittest

from rigidity_benchmark import structure72_design as d, structure72_score as full
from rigidity_benchmark import structure72_partial_score as partial

spec = importlib.util.spec_from_file_location("fixtures", Path(__file__).with_name("test_structure72_score.py"))
fixtures = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixtures)


def missing(harmed):
    cell = partial.CELL
    data = fixtures.synthetic(cell, harmed)
    slots = d.slots(d.build(cell))
    for name in ("rows", "histories"):
        data[name] = [r for r in data[name] if r["owner"] != 13]
    data["audit"] = [r for r in data["audit"] if slots[r["slot"]]["owner"] != 13]
    return data


class InterruptedPanel(unittest.TestCase):
    def test_observed_and_planned(self):
        report = missing(20)
        result = partial.score(report)
        expected = full.evidence(d.build(partial.CELL), fixtures.synthetic(partial.CELL, 20))
        del expected[12]
        self.assertEqual(result["all_notes"], full.panel(expected))
        self.assertEqual(result["available"], dict.fromkeys(d.ARMS[1:], 31))
        p = result["primary"]
        self.assertEqual((p["observed_delta_count"], p["observed_n"], p["planned_n"]), (57, 93, 96))
        self.assertEqual(p["planned_difference_bounds"], [54/96, 60/96])
        self.assertIsNone(p["exact_p"])
        self.assertIsNone(p["interval"])
        ledger = result["accounting"]
        self.assertEqual((ledger["logical"], ledger["attempts"], ledger["terminal"]), (1117, 1117, 1116))
        self.assertEqual(ledger["by_phase"]["practice_unresolved"]["unknown"]["input_tokens"], 1)
        self.assertEqual(ledger["by_phase"]["test_final"]["unknown"]["reasoning_tokens"], 992)
        self.assertEqual(ledger["by_phase"]["practice_final"]["reported"]["input_tokens"], 62 * 7)

    def test_reverse_rejection_and_retry(self):
        report = missing(0)
        g = d.build(partial.CELL)["groups"][0]
        choices = {i["arm"]: i["slot"] for i in g["sequence"] if i["changed"] and i["width"] == 2}
        rows = {r["slot"]: r for r in report["rows"]}
        rows[choices["facts"]]["result"] = dict(plan=d.anchors(g)[0], delivered=True, cost=34)
        rows[choices["awm_lm"]]["result"] = dict(plan="ZZZZ", delivered=False, cost=8)
        action = next(x for x in report["audit"] if x["slot"] == choices["procedure"])
        usage = dict(input_tokens=None, output_tokens=None, reasoning_tokens=None)
        action["physical_attempts"].insert(0, dict(status="http_429", usage=usage))
        result = partial.score(report)
        self.assertEqual(result["primary"]["planned_difference_bounds"], [-4/96, 2/96])
        multi = result["assigned"]["reversed_multi"]
        self.assertEqual(multi["arms"]["awm_lm"]["rejection_bill"], 8)
        self.assertEqual(multi["versus_facts"]["awm_lm"]["planned_switch_bounds"], [-4, 4])
        self.assertEqual(multi["versus_facts"]["procedure"]["A_to_optimal"], 1)
        self.assertEqual(result["accounting"]["attempts"], 1118)
        self.assertEqual(result["accounting"]["by_phase"]["test_failed_attempt"]["n"], 1)

    def test_ineligible_writer_and_exclusions(self):
        report = missing(0)
        h = report["histories"][-1]
        h["old"] = [dict(delivered=False)] * 2
        h["notes"]["awm_lm"] = h["notes"]["awm_rule"] = None
        skipped = d.build(partial.CELL)["groups"][-1]["writing"]["awm_lm"]
        report["audit"] = [a for a in report["audit"] if a["slot"] != skipped]
        result = partial.score(report)
        self.assertEqual(result["all_notes"]["histories"], 30)
        self.assertEqual(result["accounting"]["unneeded_inductions"], 1)
        self.assertEqual(result["accounting"]["attempts"], 1116)
        report["audit"].append(dict(report["audit"][0], slot=partial.STOP))
        with self.assertRaises(ValueError):
            partial.score(report)
        with self.assertRaises(ValueError):
            partial.score(fixtures.synthetic(partial.CELL, 0))

    def test_ten_slots_and_nine_eligible_panels(self):
        scores = {c: full.score(c, fixtures.synthetic(c, 8 if c == "l56-route" else 0)) for c in d.CELLS}
        unchanged = full.joint_summary(scores)
        scores[partial.CELL] = partial.score(missing(32))
        result = partial.joined(scores)
        self.assertEqual(result["family_size"], 10)
        self.assertIsNone(result["holm"][partial.CELL])
        self.assertEqual(result["holm"], {**unchanged["holm"], partial.CELL: None})
        self.assertEqual(result["supported"], [])
        self.assertFalse(result["eligible_for_control_review"])
        scores["l56-route"] = full.score("l56-route", fixtures.synthetic("l56-route", 9))
        result = partial.joined(scores)
        self.assertTrue(result["eligible_for_control_review"])
        self.assertEqual(result["supported"], ["l56-route"])
        del scores[partial.CELL]
        with self.assertRaises(ValueError):
            partial.joined(scores)


if __name__ == "__main__":
    unittest.main()
