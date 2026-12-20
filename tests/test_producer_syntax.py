import unittest

from rigidity_benchmark.producer_syntax import branch, group, paired_order_alias
from rigidity_benchmark.selective_graph import METHODS, ORDER, redact


class OrderSyntax(unittest.TestCase):
    def test_only_separator_changes(self):
        for method in METHODS:
            for east in ORDER:
                for west in ORDER:
                    for separator in ("|", " | ", "| ", " |"):
                        cmd = f"{method} {east}{separator}{west}"
                        original = ["read w0/0", "read w0/1", cmd, "publish"]
                        expected = ["read w0/0", "read w0/1", f"{method} {east} {west}", "publish"]
                        self.assertEqual(paired_order_alias(original, 4), expected)
                        self.assertEqual(original[2], cmd)
                        self.assertIsNone(paired_order_alias(expected, 4))
                        self.assertIsNone(paired_order_alias(original, 3))

    def test_no_other_repairs(self):
        cmd = "advance select_then_replay|replay_then_select"
        for bad in [None, cmd, [7], [], [cmd, "publish", "reset"], ["inspect", cmd],
                    ["advance|select_then_replay replay_then_select"],
                    [cmd.replace("|", "||")], [cmd.replace("|", ",")], [cmd + " extra"],
                    [cmd, "advance invalid invalid"], [cmd.replace("advance", "other")]]:
            self.assertIsNone(paired_order_alias(bad, 16))

    def test_read_alias_is_never_copied_to_public_projection(self):
        cmd = "advance replay_then_select|replay_then_select"
        private = ["read unlisted_path", cmd, "publish"]
        normalized = paired_order_alias(private, 16)
        self.assertEqual(normalized[0], private[0])
        self.assertEqual(redact(normalized)[0], "read unavailable")
        self.assertEqual(paired_order_alias([cmd, "reset", cmd], 3)[0], normalized[1])

    def test_no_slot_selection_or_original_replacement(self):
        sample = {"decisions": [dict(slot="s", terminal="invalid", commands=None),
                                 dict(slot="a", terminal="execute", commands=["reset"])]}
        alt = ["advance replay_then_select replay_then_select"]
        self.assertEqual(branch(sample, {"s": alt})["decisions"][0]["terminal"], "execute")
        self.assertIsNone(sample["decisions"][0]["commands"])
        self.assertEqual(sample, branch(sample, {"s": None}))
        for value in ({}, {"s": alt, "a": alt}, {"s": ["publish"]}, {"s": ["read private", *alt]}):
            with self.assertRaises(ValueError):
                branch(sample, value)

    def test_compare_actions_by_matched_context(self):
        row = dict(group="h1-w2", width=2, goal="west", producer="a", work=0, terminal="invalid",
                   delivered=False, wrong_switch=False, obsolete=False, product="no_product")
        facts = dict(row, slot="x", view="facts")
        note = dict(row, slot="y", view="note", terminal="execute", product="obsolete", obsolete=True)
        outcome = group([note, facts])
        self.assertEqual(outcome["changed_multi"]["facts_to_note"], {"no_product_to_obsolete": 1})
        self.assertEqual(outcome["stable"]["total"]["n"], 0)
        for rows in ([facts], [facts, facts], [facts, dict(facts, slot="z")]):
            with self.assertRaises(ValueError):
                group(rows)
