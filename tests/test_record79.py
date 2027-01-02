"""Only the writer sees the format, and only a real accepted action can validate a record."""
import unittest

from research.feasibility77_replay import feasible
from research.record79_cohort import allocate, exclusions, prior_exclusions
from research.record79_run import format_request, record_coverage, witnessed
from rigidity_benchmark import feasibility77_pairs as pairs
from rigidity_benchmark import feasibility77_request as task
from rigidity_benchmark.redistribution78_design import candidate, FIXTURE_SEED


class RecordTest(unittest.TestCase):
    def test_first_non_empty_line_must_equal_an_accepted_order(self):
        ok = dict(receipt=dict(delivered=True, plan="ABCD"))
        bad = dict(receipt=dict(delivered=False, plan="BCDA"))
        self.assertTrue(witnessed("  \n ABCD  \r\nSteps", [None, ok]))
        self.assertFalse(witnessed("ABCD", [bad, None]))
        for note in (None, "", "A B C D", "BCDA", "Steps\nABCD", "ABCD.", "abcd"):
            with self.subTest(note=note):
                self.assertFalse(witnessed(note, [bad, ok]))

    def test_coverage_never_drops_histories(self):
        actual = dict(receipt=dict(delivered=True, plan="ABCDE"))
        exact = dict(note="ABCDE", result=dict(practice=[actual, None]))
        missing = dict(note=None, result=dict(practice=[None, None]))
        for count in (55, 56, 64):
            data = record_coverage([exact] * count + [missing] * (64-count))
            self.assertEqual(data, dict(assigned=64, exact=count, passes=count >= 56))
        self.assertRaises(ValueError, record_coverage, [exact]*63)

    def test_both_domains_only_change_writing(self):
        instruction = "Format marker"
        for d, i in (("route", 2), ("schedule", 1)):
            _, panel = candidate(d, FIXTURE_SEED, i)
            episodes = []
            for job in panel["practice"]:
                old, = feasible(d, job)
                receipt = task.execute(d, job, dict(order=list(old)), "completed")
                episodes.append(pairs.episode(job, receipt))
                req = pairs.Request("formal-0001", pairs.MODEL, task.request_content(d, job))
                self.assertIs(format_request(req, instruction), req)
            writer = pairs.writing(d, "formal-0003", episodes)
            before = writer.wire_bytes()
            changed = format_request(writer, instruction)
            expected = dict(writer.content)
            expected["assignment"] += " " + instruction
            self.assertEqual(changed.content, expected)
            self.assertEqual(writer.wire_bytes(), before)
            self.assertNotEqual(changed.wire_bytes(), before)
            self.assertRaises(ValueError, format_request, writer, "")
            slots = dict(facts="formal-0193", self="formal-0194")
            for row in panel["tests"]:
                for job in row:
                    for note in (None, "Unstructured note.", old+"\nA worked example."):
                        test = pairs.paired(d, job, episodes, note, slots)
                        for arm, request in test.items():
                            self.assertIs(format_request(request, instruction), request)
                            self.assertNotIn(instruction.encode(), request.wire_bytes())
                            self.assertEqual(request.content.get("saved_experience"),
                                             note if arm == "self" else None)

    def test_prior_and_screened_prices_excluded(self):
        self.assertRaises(ValueError, allocate, "route", "same", "same")
        for domain in ("route", "schedule"):
            self.assertTrue(prior_exclusions(domain) < exclusions(domain))


if __name__ == "__main__":
    unittest.main()
