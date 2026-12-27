from collections import Counter
import unittest

from rigidity_benchmark import volume_information as info


class VolumeInformation(unittest.TestCase):
    def test_tariffs_admit_two_tied_candidates(self):
        for width in (4, 14):
            original = info.make_job((1, 2, 5, 3), width, True, False)
            self.assertEqual(info.relaxed(original), {info.FIRST, info.SECOND})
            self.assertEqual(info.optima(info.wide.feasible(original)), {info.FIRST})

    def test_one_swap_widens_without_changing_the_best_candidates(self):
        for p in info.bank():
            for m in (False, True):
                for e in (False, True):
                    x, y = [info.make_job(p, w, True, m, e) for w in (4, 14)]
                    self.assertEqual([i for i in range(7) if x["streams"][i] != y["streams"][i]], [0, 5])
                    self.assertEqual(sorted(r["volume"] for r in x["streams"]),
                                     sorted(r["volume"] for r in y["streams"]))
                    small, large = map(info.wide.feasible, (x, y))
                    self.assertLess(small.items(), large.items())
                    self.assertEqual(info.optima(small), info.optima(large))

    def test_detect_and_remove_single_field_shortcut(self):
        family = list(info.bank())
        self.assertEqual(len(family), 38)
        for params in family:
            for width in (4, 14):
                self.assertGreater(info.check_cues(params, width), 0)
                # Before exchanging the tied labels, the sign on D suffices.
                choices = Counter()
                for mirror in (False, True):
                    for exchange in (False, True):
                        j = info.make_job(params, width, True, mirror, exchange)
                        guess = info.FIRST if j["streams"][3]["volume"] < 22 else info.SECOND
                        choices[exchange] += int(info.optima(info.wide.feasible(j)) == {guess})
                self.assertEqual(choices[False], 2)
                self.assertEqual(choices[True], 0)

    def test_both_mirrors_replay_in_engine(self):
        for exchange in (False, True):
            self.assertEqual(info.verify((1, 2, 5, 3), exchange), [[2, 1, 2], [2, 5, 6]])
        with self.assertRaises(ValueError):
            info.make_job((1, 2, 5, 3), 10, True, True)

    def test_two_fields_can_still_reveal_the_best_plan(self):
        for p in info.bank():
            for w in (4, 14):
                for m in (False, True):
                    for e in (False, True):
                        j = info.make_job(p, w, True, m, e)
                        c, d = (j["streams"][i]["volume"]-22 for i in (2, 3))
                        guess = info.FIRST if c*d > 0 else info.SECOND
                        self.assertEqual(info.optima(info.wide.feasible(j)), {guess})

    def test_count_scenes_once_across_repeated_calls(self):
        for design, size, per_price in [(info.wide, 2, 96), (info.crossed, 5, 40)]:
            plan = info.json.loads((info.ROOT / design.STUDY / "plan.json").read_bytes())
            for group in plan["schedule"]:
                seq = group["sequence"]
                self.assertEqual(len(seq), 8*size)
                for i in range(0, len(seq), size):
                    keys = {(x["scene"], x["changed"], x["width"], x.get("twin"))
                            for x in seq[i:i+size]}
                    self.assertEqual(len(keys), 1)
                self.assertEqual(len({x["scene"] for x in seq}), 8)
            result = info.audit(plan)
            for setting in ("stable", "changed"):
                self.assertEqual(result["multiple_"+setting+"_jobs"], per_price)
                self.assertEqual(result["multiple_"+setting+"_solved"], per_price)
            if design is info.wide:
                self.assertEqual(result["single_changed_solved"], 0)
                self.assertEqual(result["single_stable_solved"], 32)
