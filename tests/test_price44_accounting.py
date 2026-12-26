from unittest import TestCase

from rigidity_benchmark.price44_accounting import breakdown


def pair(note, off):
    def outcome(code):
        charge = {"old": 34, "best": 22, "middle": 32, "fail": 19}[code]
        return dict(price=charge, old=code == "old", delivered=code != "fail",
                    regret=charge-22 if code != "fail" else None)
    a, b = outcome(note), outcome(off)
    return dict(primary=a["old"]-b["old"], note=a, off=b, excess_delta=None if "fail" in (note, off)
                else a["price"]-b["price"])


class Components(TestCase):
    def test_failure_vs_cheaper(self):
        rescue = breakdown([pair("old", "fail")])
        extra = breakdown([pair("old", "best")])
        self.assertEqual(rescue["signed_old"], extra["signed_old"])
        self.assertEqual(rescue["joint"]["n"], 0)
        self.assertEqual(rescue["old_vs_failed"], 1)
        self.assertEqual(extra["joint"]["price_difference"], 12)
        self.assertEqual(extra["old_vs_cheaper"], 1)

    def test_nonoptimal_alternative_offsets_the_gap(self):
        result = breakdown([pair("old", "middle")])
        self.assertEqual(result["joint"], dict(n=1, price_difference=2, old_contribution=12,
                                               other_contribution=-10))

    def test_zero_signal_can_hide_a_cost(self):
        result = breakdown([pair("old", "best"), pair("fail", "old")])
        self.assertEqual(result["signed_old"], 0)
        self.assertEqual(result["joint"]["price_difference"], 12)

    def test_reverse_and_same(self):
        result = breakdown([pair("middle", "old"), pair("old", "old"), pair("fail", "fail")])
        self.assertEqual(result["signed_old"], -1)
        self.assertEqual(result["joint"]["price_difference"], -2)

    def test_wrong_cost_is_rejected(self):
        row = pair("old", "best")
        row["off"]["regret"] = 13
        with self.assertRaises(ValueError):
            breakdown([row])
