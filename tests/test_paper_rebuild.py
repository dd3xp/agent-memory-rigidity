from unittest import TestCase

from research.paper.rebuild import difference, group, read_table, swaps, tariff_counts, tariff_table


class PaperEstimates(TestCase):
    def test_independent_swaps_keep_scene_magnitudes(self):
        result = swaps([2, 1, 1, 0], {"net": 4, "two_sided_p": .25})
        self.assertEqual(result["nonzero"], 3)
        self.assertEqual(result["exact_tail"], "1/4")
        with self.assertRaises(ValueError):
            swaps([2, 1, 1, 0], {"net": 4, "two_sided_p": .125})

    def test_cancelling_losses_survive(self):
        pairs = [dict(a=True, b=False), dict(a=False, b=True)]
        cells = difference(pairs, bool, "a", "b")
        self.assertEqual((cells["loss"], cells["rescue"]), (1, 1))
        self.assertEqual(cells["reference"], cells["treatment"])

    def test_scenes_require_distinct_slots_and_arms(self):
        for second in (dict(slot="a", arm="off"), dict(slot="b", arm="note")):
            with self.assertRaises(ValueError):
                group([dict(slot="a", arm="note"), second], lambda x: 1, "arm")

    def test_cost_table_refuses_to_hide_a_missing_pair(self):
        data = {price: {str(k): dict(joint=4, mean=k) for k in (1, 2, 4, 8)}
                for price in ("low_upfront", "original")}
        analysis = {"read_cost": {"joint_changed_bytes": data}}
        self.assertIn("| Reduced first-read price | 1 | 2 | 4 | 8 |", read_table(analysis))
        data["low_upfront"]["2"]["joint"] -= 1
        with self.assertRaises(ValueError):
            read_table(analysis)


class TariffMargins(TestCase):
    def setUp(self):
        import csv
        from research.paper.rebuild import PRICED, ROOT

        with (ROOT/PRICED/"outcomes.csv").open(encoding="utf-8") as stream:
            self.rows = list(csv.DictReader(stream))

    def test_conditional_test_and_delivery_denominator(self):
        result = tariff_counts(self.rows)
        self.assertEqual(result["test"]["exact_tail"], "1/128")
        self.assertEqual(result["test"]["scenes"], 18)
        self.assertEqual(result["test"]["nonzero"], 8)
        self.assertEqual(result["joint_price"]["total"], 96)
        self.assertEqual(result["boxes"]["stable_multiple"]["both_deliver"], 17)
        self.assertEqual(len(tariff_table({"prices": result}).splitlines()), 4)

    def test_reject_repeated_or_missing_cells(self):
        for rows in (self.rows[:-1], self.rows+[self.rows[0]]):
            with self.assertRaises(ValueError):
                tariff_counts(rows)

    def test_impossible_margin_or_tariff(self):
        for i, field, value in ((0, "joint_excess_difference", "2"), (1, "note_best", "13"),
                                (2, "off_only_delivers", "1"), (3, "neither_old", "8"),
                                (3, "joint_excess_difference", "95"), (3, "note_best", "11")):
            trial = [r.copy() for r in self.rows]
            trial[i][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                tariff_counts(trial)


class TextInputs(TestCase):
    def test_only_checkout_endings_are_normalized(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from research.paper.rebuild import Records

        with TemporaryDirectory() as td:
            root = Path(td)
            inputs = Records(root)
            file = root/"test.csv"
            file.write_bytes(b"value\r\n22\r\n")
            self.assertEqual(inputs.read(".", "test.csv"), [{"value": "22"}])
            expected = inputs.used.copy()
            self.assertEqual(file.read_bytes(), b"value\r\n22\r\n")
            file.write_bytes(b"value\n22\n")
            inputs.read(".", "test.csv")
            self.assertEqual(expected, inputs.used)
            file.write_bytes(b"value\n34\n")
            inputs.read(".", "test.csv")
            self.assertNotEqual(expected, inputs.used)
