from unittest import TestCase

from research.paper.ledger_audit import contrast, submit, training
from research.paper.ledger_bundle import frozen
from research.paper.ledger_edits import Sheet, design, endpoint, ladder, new_sheet, savings


def example():
    return dict(amounts=[2, 3, 5, 7, 8, 12, 16], growing=[1, 2, 3, 4, 6, 8, 4],
                offsets=[-3, -2, -1, 0, 1, 2, 3])


def paid():
    return dict(plan="0110000", status="submitted", operations=7, delivered=True,
                totals=dict(amount=20, volume=14), cost=34,
                charges=dict(A=1, B=6, C=5, D=4, E=5, F=6, G=7))


class InvoiceTests(TestCase):
    def test_permuted_receipt(self):
        sheet = new_sheet(example(), 2)
        self.assertEqual(sheet.verify(paid(), "GFEDCBA"), "0000110")

    def test_tampering_at_fixed_price(self):
        sheet = new_sheet(example(), 2)
        for action in (dict(paid(), charges=dict(paid()["charges"], A=2, B=5)),
                       dict(paid(), operations=6), dict(paid(), status="invalid"),
                       dict(paid(), totals=dict(amount=20, volume=15)), dict(paid(), cost=33),
                       dict(paid(), delivered=False), dict(paid(), plan="0110001")):
            with self.assertRaises(ValueError):
                sheet.verify(action, "GFEDCBA")

    def test_unmatched_ledger(self):
        item = dict(changed=False, ledger="growing", width=2)
        group = dict(owner=1, mirrored=False, names="GFEDCBA")
        action = dict(item, owner=1, outcome=paid())
        self.assertEqual(submit(example(), group, item, False, action)[1], "0000110")
        with self.assertRaises(ValueError):
            submit(example(), group, item, False, dict(action, owner=2))

    def test_rejection_keeps_charges(self):
        row = dict(plan="0000000", status="submitted", operations=7, delivered=False,
                   totals=dict(amount=0, volume=0), cost=28,
                   charges=dict(zip("ABCDEFG", [7, 6, 5, 4, 3, 2, 1], strict=True)))
        sheet = new_sheet(example(), 2)
        self.assertNotIn(sheet.verify(row, "ABCDEFG"), sheet.menu())
        with self.assertRaises(ValueError):
            savings(sheet.menu(), row["plan"])

    def test_mirroring_and_repricing(self):
        plan = "0000110"
        base = new_sheet(example(), 2)
        mirror = new_sheet(example(), 2, mirrored=True)
        self.assertEqual(base.apply(plan)[1:], mirror.apply("1111001")[1:])
        self.assertEqual(56 - base.menu()[plan], new_sheet(example(), 2, flipped=True).menu()[plan])

    def test_bad_operands(self):
        with self.assertRaises(ValueError):
            new_sheet(dict(example(), amounts=[53]), 2)
        with self.assertRaises(ValueError):
            new_sheet(example(), 0)
        with self.assertRaises(ValueError):
            Sheet((1,) * 7, (4,) * 7, (0,) * 7, 2)

    def test_two_training_sheets(self):
        block = frozen(46)[0][0]
        self.assertEqual(len(set(training(block, True).values())), 2)
        with self.assertRaises(ValueError):
            training(dict(block, old=block["old"][:1]), False)
        with self.assertRaises(ValueError):
            training(dict(block, perm=[0] * 7), True)

    def test_old_solution_switches_roles(self):
        from collections import Counter

        block = frozen(46)[0][0]
        old = training(block, False)
        for flip in (False, True):
            menu = ladder(block, flip)[0]
            choices = dict(old, off=min(menu, key=menu.get))
            # A cheap-history selection of its own solution and a costly one of its own.
            tally = Counter()
            self.assertEqual(contrast(46, old, menu, choices, tally)[-1], 12)
            self.assertEqual(tally["positive"], 1)
            self.assertEqual(tally["pairs"], 1)
            with self.assertRaises(ValueError):
                contrast(46, old, menu, dict(choices, off=endpoint(menu)), tally)


class EditTests(TestCase):
    def test_nearer_option_off_shortest_path(self):
        m = {"0000000": 34, "1111000": 22, "1000110": 28}
        self.assertEqual(savings(m, "0000000"), (0, 0, 0, 6, 12, 12, 12, 12))
        self.assertEqual(design(m)["on_shortest"], 0)
        self.assertEqual(design(m)["closer"], 1)
        self.assertEqual(savings(m, "1111000"), (0,) * 8)

    def test_possible_bridge_in_a_different_task(self):
        m = {"0000000": 34, "1111110": 22, "1110000": 28}
        self.assertEqual(design(m)["on_shortest"], 1)
        self.assertEqual(savings(m, "0000000")[3:7], (6, 6, 6, 12))

    def test_tied_endpoints(self):
        with self.assertRaises(ValueError):
            endpoint({"0000000": 34, "1100000": 22, "1101001": 22})
        with self.assertRaises(ValueError):
            endpoint({"0000000": 34, "1001110": 34, "1111001": 22})
