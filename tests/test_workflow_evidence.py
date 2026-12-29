"""Cross-check the author guide against independent public frequency tables."""

import json
import re
import unittest
from pathlib import Path


PAPER = Path(__file__).resolve().parents[1] / "research" / "paper"
MAIN = PAPER.parent / "benchmark-results" / "release-v64-awm-main"


def table(name):
    return json.loads((PAPER / f"{name}.json").read_bytes())


class WorkflowEvidence(unittest.TestCase):
    def test_switches_costs_and_deliveries_use_different_denominators(self):
        changed = table("transfer-checks")["complete"]["changed"]
        totals = changed["totals"]
        workflow, facts = totals["procedure"], totals["facts"]
        pair = changed["versus_facts"]["procedure"]
        self.assertEqual((pair["n"], pair["joint"]), (96, 94))
        self.assertEqual((workflow["old"], facts["old"]), (18, 1))
        self.assertEqual((pair["optimal_to_old"], pair["old_to_optimal"]), (17, 0))
        self.assertEqual(pair["optimal_to_old"], workflow["old"] - facts["old"])
        self.assertEqual((facts["optimal"], workflow["optimal"]), (92, 78))
        self.assertEqual(pair["excess"], 12 * pair["optimal_to_old"] - 2)
        self.assertEqual(pair["excess"], 202)
        gain = workflow["delivered"] - facts["delivered"]
        self.assertEqual((workflow["delivered"], gain), (96, 2))
        self.assertEqual(workflow["price"] - facts["price"], gain * 98)
        for key, missed in (("awm_lm", 3), ("awm_rule", 4)):
            self.assertEqual(totals[key]["old"], 0)
            self.assertEqual(pair["n"] - totals[key]["delivered"], missed)

    def test_two_filters_keep_different_pairs(self):
        complete = table("transfer-checks")["complete"]
        rows = complete["both_stable"].values()
        self.assertEqual(sum(row["common_stable"] for row in rows), 94)
        self.assertEqual(sum(row["harm"] for row in rows), 16)
        self.assertEqual(sum(row["miss"] for row in rows), 2)
        changed = complete["changed"]["versus_facts"]["procedure"]
        self.assertEqual((changed["joint"], changed["joint_to_old"]), (94, 17))

    def test_missing_is_distinct_from_a_returned_zero(self):
        partial = table("transfer-checks")["partial"]
        self.assertEqual(partial["missing"], 2)
        changed = partial["methods"]["procedure"]["changed"]
        self.assertEqual((changed["observed"], changed["old"]), (95, 0))
        self.assertEqual(partial["methods"]["awm_lm"]["stable"]["observed"], 95)

    def test_widths_share_histories(self):
        summary = table("transfer-checks")
        rounds = table("cross-round")
        same = table("shared-history")["gemini35"]["same_history"]
        counts = {bits: pair[1] for bits, pair in rounds["harm_patterns"].items()}
        tally = {str(i): sum(n for bits, n in counts.items() if bits.count("1") == i)
                 for i in range(4)}
        self.assertEqual(tally, summary["complete"]["excess_old"]["distribution"])
        self.assertEqual(sum(counts.values()), same["draws"])
        self.assertEqual((same["draws"] - tally["0"], same["triple"]), (8, 4))
        self.assertEqual(tally["3"], same["triple"])
        widths = [sum(n for bits, n in counts.items() if bits[i] == "1") for i in range(3)]
        self.assertEqual(widths, rounds["harm_by_width"][1])
        self.assertEqual(widths, [5, 6, 6])
        self.assertEqual(sum(widths), summary["complete"]["excess_old"]["sum"])

    def test_legal_repairs_are_separate_from_submissions(self):
        geometry = table("transfer-checks")["geometry"]
        raw = json.loads((MAIN / "main-aggregates.json").read_bytes())
        cells = raw["models"]["gemini-3.5-flash-lite"]["scientific"]["assigned"]["cells"]
        for width, reachable in (("2", 0), ("8", 22), ("16", 32)):
            graph = geometry[width]
            self.assertEqual(graph["jobs"] - graph["chains"].get("0", 0), reachable)
            self.assertEqual(cells[f"{width}-changed"]["totals"]["procedure"]["old"], 6)

    def test_cue_contrasts_count_origins_and_histories(self):
        pooled = table("cue-neighbours")["v66"]["strict"]["pooled"]
        cells = pooled["cells"]
        self.assertEqual(sum(cells.values()), pooled["origins"])
        self.assertEqual(pooled["origins"] - cells["incomplete"] - cells["control_costly"], 17)
        self.assertEqual((cells["name_only"], cells["other_only"]), (9, 1))
        self.assertEqual(pooled["histories"]["name_only"], 5)

    def test_position_comparison_pools_only_the_workflow(self):
        placement = table("transfer-checks")["placement"]
        choices = table("placement-choice")["v69_by_control"]
        randomization = table("order-randomization")
        self.assertEqual(set(choices), {"facts", "awm_rule"})
        totals = [sum(col) for col in zip(*randomization["strata"].values())]
        distribution = placement["main"]["distribution"]
        self.assertEqual(totals, [distribution[k] for k in ("1", "-1", "0")])
        self.assertEqual(totals, [9, 1, 26])
        numerator, denominator = randomization["primary_sign_test"]
        self.assertEqual(numerator / denominator, placement["preregistered_p"])
        positions = ("early", "near", "after")
        for control, group in choices.items():
            for material, key in (("procedure", "procedure"), (control, "comparator")):
                layouts = group["arms"][material]["layouts"]
                low = [layouts[pos]["changed"]["low"] for pos in positions]
                self.assertEqual(low, placement["controls"][control]["counts"][key])
        for arm in choices["facts"]["arms"].values():
            self.assertEqual(arm["layouts"]["near"]["both_low"], 18)
        demo = choices["awm_rule"]["arms"]
        self.assertEqual(demo["procedure"]["layouts"]["near"]["both_low"], 17)
        self.assertEqual(demo["awm_rule"]["layouts"]["near"]["both_low"], 15)
        self.assertEqual(demo["awm_rule"]["layouts"]["after"]["both_low"], 18)
        paid = {}
        for pos in positions:
            entries = [c["arms"]["procedure"]["layouts"][pos]["changed"] for c in choices.values()]
            self.assertEqual(sum(e["low"] for e in entries), placement["changed"][pos]["optimal"])
            paid[pos] = sum(e["paid"] for e in entries)
        self.assertEqual((paid["early"], paid["near"]), (902, 804))
        self.assertEqual(paid["early"] - paid["near"], placement["total_saving"])
        self.assertEqual(placement["total_saving"] - placement["joint_saving"], 14)

    def test_guide_points_to_local_evidence(self):
        guide = (PAPER / "WORKFLOW-EVIDENCE.zh-CN.md").read_text(encoding="utf8")
        links = re.findall(r"\]\(([^)]+)\)", guide)
        self.assertIn("PLACEMENT-CHOICE.zh-CN.md", links)
        for link in links:
            path = (PAPER / link).resolve()
            self.assertTrue(path.is_relative_to(PAPER.parents[1]) and path.is_file(), link)


if __name__ == "__main__":
    unittest.main()
