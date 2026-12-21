"""The two authors in a panel share decisions even under the null."""
from collections import Counter
from itertools import product
import unittest

from rigidity_benchmark import note_reversal as nr


def scene(target, reference, matched, expired):
    return nr.Scene(target, nr.Arm("r", None, reference, 0),
                    nr.Arm("m", target, matched, 0), nr.Arm("s", 1-target, expired, 0))


def direct(x, y):
    """One gate per direction, summing over the same six physical decisions."""
    ro, mo, so = x
    ri, mi, si = y
    total = 0
    if mo == 0 and ro != 0:
        if (ri, si) == (1, 0):
            total += 1
        if (ri, si) == (0, 1):
            total -= 1
    if mi == 1 and ri != 1:
        if (ro, so) == (0, 1):
            total += 1
        if (ro, so) == (1, 0):
            total -= 1
    return total


class Reversals(unittest.TestCase):
    def test_all_four_to_the_six_outcomes_and_joint_swaps(self):
        for values in product((0, 1, 2, None), repeat=6):
            x, y = values[:3], values[3:]
            obtained = nr.assignments(scene(0, *x), scene(1, *y))
            target = tuple(direct(a, b) for a in (x, x[::-1]) for b in (y, y[::-1]))
            self.assertEqual(obtained, target)
            self.assertEqual(sum(obtained), 0)

    def test_counterexample_to_independent_author_flips(self):
        # Two reverse events can coexist. Two forward events cannot.
        mass = nr.assignments(scene(0, 1, 0, 0), scene(1, 0, 1, 1))
        self.assertEqual(mass, (-2, 1, 1, 0))
        self.assertEqual(nr.exact([mass])["two_sided_p"], .25)

    def test_exact_tail_and_ties_use_the_joint_distribution(self):
        clusters = [(-2, 1, 1, 0), (0, 0, 0, 0), (1, -1, 0, 0)]*2
        total = nr.exact(clusters)
        brute = Counter(sum(row) for row in product(*clusters))
        self.assertEqual(dict(total["distribution"]), dict(brute))
        self.assertEqual(total["assignments"], 4**len(clusters))
        self.assertEqual(total["extreme"], sum(n for k, n in brute.items() if abs(k) >= 2))
        self.assertEqual(nr.exact([(0, 0, 0, 0)])["two_sided_p"], 1)
        with self.assertRaises(ValueError):
            nr.exact([(1, -1)])

    def test_non_delivery_can_hide_two_distinct_mechanisms(self):
        changed = scene(1, 1, 1, 0)
        a = nr.classify(scene(0, None, 0, None), changed)
        b = nr.classify(scene(0, 2, 0, None), changed)
        self.assertEqual((a["signed"], b["signed"]), (1, 1))
        self.assertTrue(a["from_absent"] and not b["from_absent"])
        self.assertTrue(not a["from_wrong"] and b["from_wrong"])
        other = nr.classify(scene(0, 2, 0, None), scene(1, 1, 1, 2))
        self.assertTrue(other["gain_loss"] and not other["forward"])

    def test_four_submissions_do_not_imply_one_route(self):
        def arm(label, order, method="lookup"):
            return nr.Arm(label, None, order, 12288, "w1", method)
        stable = nr.Scene(0, arm("a", 2), arm("b", 0), arm("x", None))
        changed = nr.Scene(1, arm("c", 1), arm("y", None), arm("d", 0))
        alt = nr.Scene(1, changed.ref, changed.matched, arm("d", 0, "advance"))
        self.assertTrue(nr.classify(stable, changed)["common_site_method"])
        self.assertTrue(nr.classify(stable, alt)["from_wrong"])
        self.assertFalse(nr.classify(stable, alt)["common_site_method"])

    def test_unrelated_note_and_bad_rotation_rejected(self):
        specs, table = [], {}
        for t in (0, 1):
            for arm, author in [("none", None), ("stale", 2-t), ("matched", t+1)]:
                slot = f"{t}{arm}"
                specs.append(dict(slot=slot, target=t, width=1, note_owner=author,
                                  stale=1-t, arm=arm, rotation=0))
                table[slot] = dict(slot=slot, block="1", width="1", rotation="0",
                                   source=str(author or ""), view=arm, target=str(t), work="0",
                                   published_orders="", final_site="", final_method="",
                                   delivered="False", product="no_product")
        p = dict(edge=[0, 1], sources=[1, 2], owner=1, sequence=specs)
        args = (p, table, 1, "none", {"none", "matched", "stale"})
        self.assertEqual(len(nr.scenes(*args)), 2)
        specs[-1]["rotation"] = 1
        table["1matched"]["rotation"] = "1"
        with self.assertRaises(ValueError):
            nr.scenes(*args)
        specs[-1]["rotation"] = 0
        table["1matched"]["rotation"] = "0"
        specs[-1]["note_owner"] = 1
        table["1matched"]["source"] = "1"
        with self.assertRaises(ValueError):
            nr.scenes(*args)


if __name__ == "__main__":
    unittest.main()
