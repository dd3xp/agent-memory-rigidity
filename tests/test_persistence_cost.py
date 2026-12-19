"""Cost curves include failures and restrict comparisons to identical opportunity sets."""
from unittest import TestCase

from rigidity_benchmark.persistence_cost import curves


class Costs(TestCase):
    def test_incomplete_and_recovered(self):
        valid = dict(source="eligible", current="B", bare_work=10, bare_delivered=1,
                     aligned_work=5, aligned_delivered=0, outdated_work=13, outdated_delivered=1)
        missing = valid.copy()
        del missing["aligned_work"]
        fork = dict(withdraw_work=3, withdraw_delivered=1, keep_work=4, keep_delivered=0)
        s = curves([valid, missing, valid | {"source": "no_inspection"}], [fork], 10, 3)
        self.assertEqual(s["assigned"], 3)
        self.assertEqual(s["all_three"], 1)
        self.assertEqual(s["complete"]["aligned"]["n"], 1)
        self.assertEqual(s["complete"]["aligned"]["delivered"], 0)
        self.assertEqual(s["complete"]["outdated"]["curve"],
                         [{"work": 10, "releases": 0}, {"work": 13, "releases": 1}])
        self.assertEqual(s["final_decision_at_matched_rejections"]["keep"]["work"], 4)
        self.assertEqual(s["by_current"]["A"]["bare"]["n"], 0)
