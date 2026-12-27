from collections import Counter
import unittest

from rigidity_benchmark import crossed48_design as d


class CrossedDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = d.build("a"*64)

    def test_geometry(self):
        result = d.qualification(self.plan)
        self.assertEqual(result["jobs"], 100)
        self.assertTrue(all(min(row) > 0 for row in result["replacement_counts"]))

    def test_assignments_balance_conditionally(self):
        self.assertEqual(len(d.ARMS), 30)
        for pos in range(5):
            group = [x for x in d.ARMS if x[pos] == "facts"]
            self.assertEqual(len(set(group)), 6)
            for x in group:
                self.assertEqual(Counter(x), {"facts": 1, "left": 2, "right": 2})
        for codes in ([0]*79, [30]*80, [False]*80, [-1]*80):
            with self.assertRaises(ValueError):
                d.assign(self.plan, codes)

    def test_pin_and_slots(self):
        self.assertEqual(len(d.assign(self.plan, [0]*80)), 400)
        self.assertEqual(len(d.allowed_slots(self.plan)), 460)
        plan = d.build("a"*64)
        plan["schedule"][0]["sequence"][5]["twin"] ^= 1
        with self.assertRaises(ValueError):
            d.allowed_slots(plan)

    def test_two_authors_receive_the_same_old_inputs(self):
        authors = list(d.authors(self.plan))
        self.assertEqual(len(authors), 20)
        for a, b in zip(authors[::2], authors[1::2], strict=True):
            self.assertFalse(set(a["acquisition"]) & set(b["acquisition"]))
            for i in range(2):
                self.assertEqual(d.wide.task(a, old=i), d.wide.task(b, old=i))
