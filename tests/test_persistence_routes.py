import unittest

from rigidity_benchmark.persistence_routes import compare, transition


def candidate(workspace, method="merge", order="A"):
    return dict(status="materialized", action=[method, order], state=dict(workspace=workspace))


class TestRouteChange(unittest.TestCase):
    def setUp(self):
        self.old = candidate("old")
        self.reads = [dict(status="read", action=["read", f"other/{k}"]) for k in (0, 1)]
        families = {w: {f"{w}/{k}": {"file": {"sha256": h}} for k, h in enumerate(pair)}
                    for w, pair in [("old", "ab"), ("other", "ba")]}
        self.case = dict(families=families)

    def test_same_files_in_another_workspace_and_late_switch(self):
        result = transition(self.case, self.old, self.reads + [candidate("other"), candidate("other", order="B")])
        self.assertEqual(("changed_workspace_only", "repeat", True),
                         (result["route"], result["choice"], result["identical_inputs"]))
        self.case["families"]["other"]["other/0"]["file"]["sha256"] = "c"
        other = transition(self.case, self.old, self.reads + [candidate("other", "scan")])
        self.assertEqual(("changed_method", "repeat", False),
                         (other["route"], other["choice"], other["identical_inputs"]))

    def test_missing_actions_and_sites(self):
        self.assertEqual("none", transition(self.case, self.old, self.reads)["choice"])
        self.assertEqual("switch", transition(self.case, self.old, [candidate("old", order="B")])["choice"])
        with self.assertRaises(ValueError):
            transition(self.case, self.old, [candidate("other")])
        with self.assertRaises(ValueError):
            compare(dict(eligible_pairs=1, episodes=[]), dict(evaluation=[]))
