"""Release-backed checks of opportunity counts, censoring and physical paths."""

from dataclasses import replace
import unittest

from research.paper.acquisition_roles import encode
from research.paper.cue_comparison import contrast, matched, tables
from research.paper.cue_inputs import DATA, all_panels, learning
from research.paper.cue_policies import predictions


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panels = all_panels()
        cls.files = tables(cls.panels)

    def test_public_projection(self):
        for name, rows in self.files.items():
            self.assertEqual(encode(rows), (DATA / name).read_bytes())

    def test_unique_physical_cells_not_assignment_count(self):
        self.assertEqual(len({(p.version, p.scene) for p in self.panels}), 80)
        self.assertEqual(len(self.panels), 112)
        self.assertEqual(sum(len(p.actual) for p in self.panels), 448)
        for panel in self.panels:
            runs = panel.certificate.options.values()
            self.assertEqual(len(runs), 4)
            self.assertEqual(sum(r.delivered for r in runs), 1)
            self.assertEqual({r.work for r in runs}, {13056})

    def test_name_matching_does_not_consult_old_data(self):
        for panel in self.panels:
            q = predictions(panel.screen)
            self.assertTrue(panel.certificate.options[q["same_rank"]].delivered)
            self.assertFalse(panel.certificate.options[q["reverse_rank"]].delivered)
            if panel.mode in ("empty", "masked"):
                self.assertEqual(panel.screen.successes, ())
                self.assertIsNone(q["one_example"])
            else:
                self.assertEqual(q["same_rank"], q["parts_only"])
                self.assertEqual(q["parts_only"], q["one_example"])

    def test_actual_successful_examples_only(self):
        records = learning()
        self.assertEqual(len(records), 32)
        self.assertEqual(sum(x["outcome"] == "delivered" for x in records.values()), 29)
        for panel in self.panels:
            bank = panel.screen.successes
            if panel.mode == "paired":
                self.assertEqual(len(bank), 2)
                self.assertIsNone(predictions(panel.screen)["whole"])
                for record in bank:
                    self.assertEqual(sum(a != b for a, b in zip(record.views, panel.screen.requested)), 1)
            elif panel.mode == "full":
                self.assertTrue(4 <= len(bank) <= 8)
                self.assertIsNotNone(predictions(panel.screen)["whole"])

    def test_no_action_does_not_count_as_agreement(self):
        x = next(x for p in self.panels for x in p.actual.values() if x.published is None)
        r = contrast(None, None, x)
        self.assertEqual((r["no_product"], r["product_match"], r["path_match"]), (1, 0, 0))

    def test_product_does_not_fix_path(self):
        p = self.panels[0]
        a = next(x for x in p.actual.values() if x.published is not None)
        run = p.certificate.options[a.published]
        x = replace(a, commands=run.commands, costs=run.costs)
        self.assertEqual(contrast(run, x.published, x)["path_match"], 1)
        for variant in (replace(x, costs=x.costs[::-1]), replace(x, catalog=0),
                        replace(x, commands=x.commands[::-1])):
            r = contrast(run, variant.published, variant)
            self.assertEqual((r["product_match"], r["path_match"]), (1, 0))

    def test_observed_and_agreement_totals(self):
        summary = [r for r in self.files["observed.csv"] if r["role"] == "all"]
        for r in summary:
            self.assertEqual(r["decisions"], r["delivered"] + r["wrong"] + r["no_product"])
            self.assertEqual(r["product_match"], r["matched_delivery"] + r["matched_error"])
            self.assertLessEqual(r["path_match"], r["product_match"])
        ranks = [r for r in summary if r["policy"] == "same_rank"]
        self.assertEqual([sum(r[k] for r in ranks) for k in
                          ("delivered", "wrong", "no_product", "product_match", "path_match")],
                         [384, 26, 38, 384, 127])

    def test_condition_switches_preserved(self):
        rows = [r for r in self.files["matched.csv"] if r["stratum"] == "four_paths_old_to_correct"]
        by_mode = {r["mode"]: r for r in rows if r["policy"] == "same_rank"}
        self.assertEqual(by_mode["masked"]["product_match"], 0)
        self.assertEqual(by_mode["full"]["product_match"], 4)
        self.assertEqual(by_mode["full"]["path_match"], 1)
        self.assertFalse(any(r["predictions"] for r in rows
                             if r["mode"] == "masked" and r["policy"] == "whole"))

    def test_missing_bank_breaks_join(self):
        reduced = [p for p in self.panels if p.version != 35 or p.mode != "masked"]
        with self.assertRaises(ValueError):
            matched(reduced)

    def test_v34_check_against_already_published_commands(self):
        from research.paper.opposed_sources import release
        from research.paper.acquisition_roles import read

        prior = read(release(34) / "demonstrations/controls.json")
        self.assertEqual(prior["success"]["exact"], 32)
        actual = next(r for r in self.files["observed.csv"]
                      if r["version"] == 34 and r["policy"] == "whole" and r["role"] == "all")
        self.assertEqual(sum(prior["first_menu_policy_matches"].values()), actual["path_match"])
