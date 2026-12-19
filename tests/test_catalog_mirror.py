import unittest

from rigidity_benchmark.catalog_mirror import run


class MirrorTest(unittest.TestCase):
    def test_reversing_the_old_rule_distinguishes_otherwise_identical_traces(self):
        data = run()
        self.assertEqual((data["model_calls"], data["prior_releases"], data["paths"]), (0, 32, 384))
        a, b = (data["results"][k] for k in ("A", "B"))
        self.assertEqual([a["identical_paths"], b["identical_paths"]], [64, 0])
        self.assertEqual(a["policies"]["repeat_history"], a["policies"]["fixed_A"])
        self.assertEqual(a["policies"]["repeat_history"], b["policies"]["repeat_history"])
        self.assertEqual(b["policies"]["repeat_history"]["interaction"], 1)
        self.assertEqual(b["policies"]["fixed_A"]["interaction"], -1)
        for record in (a, b):
            for policy in record["policies"].values():
                for rule in ("stable", "changed"):
                    self.assertEqual(policy[rule]["final"], 0)
                    self.assertEqual(policy[rule]["work"], 256*policy[rule]["wrong"])
