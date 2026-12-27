"""The paired supplement must distinguish two worlds indistinguishable in H and V."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
import unittest

from rigidity_benchmark.relay59_design import STUDY


ROOT = Path(__file__).resolve().parents[1]/"research"/"benchmark-results"/STUDY
example = runpy.run_path(str(ROOT/"delivery_examples.py"))["demonstrate"]
verify = runpy.run_path(str(ROOT/"paired_outcomes.py"))["verify"]


class GoalPairing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = json.loads((ROOT/"plan.json").read_bytes())
        cls.worlds = {a: example(plan, a) for a in ("procedure", "facts")}

    def test_same_flags_different_delivery(self):
        for arm, data in self.worlds.items():
            forward = arm == "procedure"
            self.assertTrue(data["shared"]["flags"]["amplification" if forward else "reverse"])
            self.assertEqual(data["shared"]["H"]["difference"]["numerator"], 6 if forward else -6)
            for key, count in (("errors_on_different_goals", 6), ("errors_on_same_goal", 0)):
                alt = data[key]
                self.assertEqual(alt["opposite_menu_on_old_loss"]["present"][arm]["both"], count)
                self.assertEqual(alt["delivery"][arm]["absent_only"], count)

    def test_impossible_repair_even_with_preserved_totals(self):
        data = self.worlds["procedure"]
        wrong = deepcopy(data["errors_on_same_goal"])
        wrong["opposite_menu_on_old_loss"] = data["errors_on_different_goals"]["opposite_menu_on_old_loss"]
        with self.assertRaises(ValueError):
            verify(data["shared"], wrong)

    def test_distinguish_a_reverse_case_from_the_original(self):
        x, y = self.worlds["procedure"], self.worlds["facts"]
        with self.assertRaises(ValueError):
            verify(x["shared"], y["errors_on_same_goal"])
