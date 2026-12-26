"""Invented menu and command sequences, independent of study releases."""

import unittest

from research.paper.side_execution import EDITS, ORDERS, execute


MENU = {"unit": ("lookup", 20, "first")}


def steps(x, target=0, reverse=False):
    order = [1, 0] if reverse else [0, 1]
    actions = ["read unit/" + str(i) for i in order]
    actions += ["lookup " + ORDERS[x // 2] + " " + ORDERS[x % 2], "publish"]
    path = [{"action": "read", "cost": 20, "site": "first", "status": "read"} for _ in order]
    edit = EDITS[x ^ target ^ 2]
    path.append({"action": "lookup", "cost": 512, "edit": edit, "status": "materialized"})
    path.append({"action": "publish", "cost": 0, "status": "published" if x == target else "rejected"})
    return actions, dict(path=path, delivered=x == target, submitted=edit, work=552)


class ExecutionTests(unittest.TestCase):
    def test_orientation_for_every_target(self):
        for x in range(4):
            for target in range(4):
                commands, path = steps(x, target)
                self.assertEqual(execute(commands, MENU, target, path).result, x ^ target)

    def test_order_changes_route_but_product_changes_do_not(self):
        def route(x, reverse):
            seq, path = steps(x, reverse=reverse)
            return execute(seq, MENU, 0, path).route
        self.assertEqual(route(0, False), route(1, False))
        self.assertNotEqual(route(1, True), route(1, False))

    def test_wrong_publish_counts_work_and_ignores_suffix(self):
        seq, path = steps(2)
        action = execute(seq + ["reset", "publish"], MENU, 0, path)
        self.assertEqual((action.result, action.steps, action.unused, action.work), (2, 4, 2, 552))

    def test_no_publish_is_not_a_wrong_product(self):
        seq, path = steps(3)
        path.update(path=path["path"][:-1], submitted=None)
        action = execute(seq[:-1], MENU, 0, path)
        self.assertIsNone(action.result)
        self.assertEqual(action.builds, 1)

    def test_reset_discards_materialization(self):
        seq, path = steps(1)
        seq.insert(-1, "reset")
        path["path"].insert(-1, {"action": "reset", "cost": 0, "status": "reset"})
        path.update(submitted=None)
        self.assertIsNone(execute(seq, MENU, 0, path).result)

    def test_duplicate_read_does_not_fill_second_slot(self):
        seq, path = steps(0)
        seq[1] = seq[0]
        with self.assertRaises(ValueError):
            execute(seq, MENU, 0, path)

    def test_rejects_edited_product_cost_and_site(self):
        for pos, key, value in ((2, "edit", "both"), (0, "cost", 1), (1, "site", "second")):
            seq, path = steps(0)
            path["path"][pos][key] = value
            with self.assertRaises(ValueError):
                execute(seq, MENU, 0, path)

    def test_nonexecution_has_no_route(self):
        path = dict(path=[], submitted=None, delivered=False, work=0)
        self.assertIsNone(execute([], MENU, 0, path).route)
