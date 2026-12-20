from itertools import product
from unittest import TestCase

from rigidity_benchmark.factual_note_margins import J, N, TARGET, margins, planning
from rigidity_benchmark.receipt_conflict_control import OUTCOMES
from rigidity_benchmark.selective_score import exact


class FactualMargins(TestCase):
    def test_every_cell_with_31_ties(self):
        for a, b in product(OUTCOMES, repeat=2):
            row = margins([(a, b)] + [("absent", "absent")]*(N-1))
            self.assertEqual(row["excess_j"], int(b == J)-int(a == J))
            self.assertEqual(row["net_deliveries"], int(b == TARGET)-int(a == TARGET))
            self.assertEqual(row["two_sided_p"], 1)
            self.assertEqual(row["lost_to_j"], int(a == TARGET and b == J))
            self.assertEqual(row["rescued_from_j"], int(a == J and b == TARGET))

    def test_all_561_sign_configurations(self):
        for a in range(N+1):
            for b in range(N+1-a):
                same = N-a-b
                row = margins([(TARGET, J)]*a + [(J, TARGET)]*b + [(J, J)]*same)
                check = exact([1]*a+[-1]*b+[0]*same)
                self.assertEqual(row["ties"], same)
                self.assertEqual(row["two_sided_p"], check["two_sided_p"])
                self.assertEqual(row["note_only_j"]-row["facts_only_j"], a-b)

    def test_fixed_controls_and_margins(self):
        fixtures = planning()["examples"]
        for name, net in (("loss", -8), ("flat", 0), ("gain", 8)):
            row = fixtures[name]
            self.assertEqual(row["net_deliveries"], net)
            self.assertEqual(row["two_sided_p"], 2/256)
            self.assertEqual(row["excess_j"], 8)
            transitions = row["transitions"]
            self.assertEqual([sum(transitions[k].values()) for k in (TARGET, "repeat", J)], [8, 16, 8])

    def test_saturation_cannot_manufacture_discordances(self):
        result = planning()
        for k, row in enumerate(result["ceilings"]):
            expected = 2**(1-(N-k)) if k < N else None
            self.assertEqual(row["minimum_two_sided_p_for_increase"], expected)
        thresholds = result["minimum_note_only_j_given_discordance"]
        self.assertIsNone(thresholds["5"])
        self.assertEqual(thresholds["6"], 6)

    def test_missing_and_unresolved_are_not_valid_nonpublications(self):
        tail = [(TARGET, J)]*(N-1)
        for prefix in ([], [None], [(J, None)], [(J, "pending")], [(J,)], [(J, J)]*2):
            with self.assertRaises(ValueError):
                margins(prefix + tail)
