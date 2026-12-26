import json
import unittest
from copy import deepcopy

from rigidity_benchmark import price44_design as pilot
from rigidity_benchmark import price_ladder_geometry as geo


class MenuGeometry(unittest.TestCase):
    def setUp(self):
        root = geo.ROOT / pilot.STUDY
        group = json.loads((root / "plan.json").read_bytes())["schedule"][0]
        self.target = pilot.anchor(group)
        block = pilot.blocks()[group["owner"] - 1]
        self.menus = [pilot.ledger(block, group, item=dict(ledger="growing", changed=True, width=k))
                      for k in (2, 3, 4)]

    def test_certificate_matches_all_public_banks(self):
        path = geo.ROOT / "identification-controls" / "price-ladders" / "environment.json"
        output = geo.certificate()
        self.assertEqual(json.loads(path.read_bytes()), output)
        self.assertEqual(output["v44_up"]["changed_operations"], {"3": 2, "4": 4})
        self.assertEqual(output["v45_up"]["changed_operations"], {"3": 5, "4": 1})
        self.assertEqual(output["v46_same"]["changed_operations"], {"4": 6})
        self.assertEqual(output["v46_up"]["prior_price"], 22)
        self.assertEqual(output["v46_same"]["prior_price"], 34)

    def test_reject_edits_to_other_parts_of_menu(self):
        for edit in ("order", "tolerance", "quantity"):
            menus = deepcopy(self.menus)
            if edit == "order":
                menus[1]["streams"].reverse()
            if edit == "tolerance":
                menus[1]["tolerance"] = 4
            if edit == "quantity":
                menus[2]["streams"][0]["amount"] += 1
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                geo.check_menu(menus, self.target)

    def test_reject_cheap_history_instead_of_expensive(self):
        fees = geo.exchange.feasible(self.menus[0])
        with self.assertRaises(ValueError):
            geo.check_menu(self.menus, min(fees, key=fees.get))


if __name__ == "__main__":
    unittest.main()
