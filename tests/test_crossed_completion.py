from unittest import TestCase

from rigidity_benchmark.crossed_completion import complete, summarize
from rigidity_benchmark.diversity_state import sites
from rigidity_benchmark.rebuild_state import EmptyGraph
from rigidity_benchmark.split_release import PAIRS


class CompletionTest(TestCase):
    def setUp(self):
        self.graph = EmptyGraph(sites(121, 4, 1), PAIRS[0], "west")
        self.addCleanup(self.graph.distance.cache_clear)
        self.site = next(iter(self.graph.menu))
        self.method = self.graph.menu[self.site][0]
        self.read = [f"read {self.site}/{j}" for j in (0, 1)]

    def check(self, commands):
        result = self.graph.evaluate("execute", commands)
        return complete(self.graph, PAIRS[1], commands, result)

    def test_short_prefix_and_reset_have_different_cost(self):
        self.assertEqual(self.check(self.read[:1])["more_work"], 6400)
        self.assertEqual(self.check(self.read)["more_work"], 512)
        self.assertEqual(self.check(self.read + ["reset"])["more_work"], 12288)

    def test_valid_candidate_only_needs_publication(self):
        commands = self.read + [" ".join((self.method, *PAIRS[1]))]
        self.assertEqual(self.check(commands)["suffix"], ["publish"])
        self.assertEqual(self.check(commands)["more_work"], 0)
        self.assertEqual(self.check(commands + ["publish"]), dict(status="accepted"))

    def test_old_candidate_can_be_superseded_only_before_publication(self):
        commands = self.read + [" ".join((self.method, *PAIRS[0]))]
        self.assertEqual(self.check(commands)["more_work"], 512)
        self.assertEqual(self.check(commands + ["publish"]), dict(status="wrong"))

    def test_blocked_or_invalid_has_no_suffix(self):
        self.assertEqual(self.check(["reset"]*16)["status"], "out_of_steps")
        self.assertEqual(self.check(["reset"]*15)["status"], "extendable")
        self.assertEqual(self.check(["read unavailable"])["status"], "stopped")
        observed = self.graph.evaluate("invalid", None)
        self.assertEqual(complete(self.graph, PAIRS[1], None, observed)["status"], "no_batch")

    def test_bounds_allow_different_arms_to_complete(self):
        groups = {"none": [{"status": "accepted"}, {"status": "extendable", "more_work": 512}],
                  "matched": [{"status": "accepted"}, {"status": "accepted"}],
                  "stale": [{"status": "wrong"}, {"status": "stopped"}]}
        x = summarize(groups)["difference_from_none"]
        self.assertEqual(x["matched"]["prefix_upper"], [0, 1])
        self.assertEqual(x["stale"]["prefix_upper"], [-2, -1])
        self.assertEqual(x["stale"]["any_unsubmitted_upper"], [-2, 0])

    def test_altered_prefix_is_rejected(self):
        observed = self.graph.evaluate("execute", self.read)
        with self.assertRaises(ValueError):
            complete(self.graph, PAIRS[1], self.read[:1], observed)
