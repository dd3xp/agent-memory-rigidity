from unittest import TestCase

from rigidity_benchmark.pair36_switch import bound, classify, link


class Transition(TestCase):
    def test_ceiling(self):
        self.assertEqual(bound()["maximum_per_target_pair"], {"00": 0, "01": 1, "10": 1, "11": 0})

    def test_lost_without_gain(self):
        flags = classify(True, True, True, "old", "target")
        self.assertTrue(flags["loss"])
        self.assertFalse(flags["opportunity"] or flags["joint"])

    def test_both_mimic_same_error(self):
        flags = classify(False, True, True, "old", "old")
        self.assertTrue(flags["joint_old"] and flags["both_old"])
        self.assertFalse(flags["exclusive_old"])

    def test_missed_vs_wrong(self):
        flags = classify(False, True, True, "none", "old")
        self.assertTrue(flags["joint"] and flags["rival_only"])
        self.assertFalse(flags["joint_old"])

    def test_complete_switch(self):
        def row(owner, old, product_id, okay):
            return dict(slot=str(owner), owner=owner, source=old, absolute=product_id, delivered=okay)

        a = dict(block=1, width=1, rotation=0, target=0, fixed_history=row(None, None, 1, False),
                 matched=row(7, 0, 0, True))
        b = dict(a, target=2, fixed_history=row(None, None, 2, True), east=row(7, 0, 0, False),
                 west=row(8, 3, 2, True))
        path = [{"status": "materialized"}, {"status": "published"}]
        trace = dict(outcome=dict(submitted="east", path=path, work=12288),
                     commands=["materialize a b", "publish"])
        data = {"None": trace, "7": trace}
        self.assertTrue(link(a, b, data)["discriminating"])
        b["east"]["owner"] = 5
        with self.assertRaises(ValueError):
            link(a, b, data)

    def test_unclassified_rejected(self):
        with self.assertRaises(ValueError):
            classify(None, True, True, "old", "target")
        with self.assertRaises(ValueError):
            classify(False, True, True, "unspecified", "none")
