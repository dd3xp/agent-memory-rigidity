"""A common record must deliver on the changed task for a note-specific loss."""
from unittest import TestCase

from rigidity_benchmark.common34_mirrors import mirror, summary


class Mirrors(TestCase):
    def setUp(self):
        base = dict(block=1, width=2, source=4, source_order=0, rotation=0)
        self.rows = {"b": dict(base, target=0, slot="b", scene=1, position=1, delivered=True),
                     "d": dict(base, target=1, slot="d", scene=2, position=6, delivered=False, follows=True)}
        self.facts = {1: dict(target=0, slot="a", delivered=False), 2: dict(target=1, slot="c", delivered=True)}
        self.paths = {k: dict(outcome=dict(submitted=None)) for k in ("c", "d")}

    def read(self):
        return summary([mirror(dict(stable="b", changed="d"), self.rows, self.facts, self.paths)])

    def test_joint_reversal(self):
        self.assertEqual(self.read()["joint_stale_product"], 1)

    def test_no_reference_delivery(self):
        self.facts[2]["delivered"] = False
        self.assertEqual(self.read()["joint"], 0)

    def test_distinguish_other_products(self):
        self.rows["d"]["follows"] = False
        self.assertEqual(self.read()["joint"], 1)
        self.assertEqual(self.read()["joint_stale_product"], 0)

    def test_different_menu(self):
        self.rows["d"]["rotation"] = 1
        with self.assertRaises(ValueError):
            self.read()
