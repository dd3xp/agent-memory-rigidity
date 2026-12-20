from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from rigidity_benchmark import competing_visibility_control as control
from rigidity_benchmark.competing_visibility_outcomes import J, examples, excess, profile
from rigidity_benchmark.receipt_visibility_control import ARMS, World


class DisclosureTest(TestCase):
    def test_reverse_goal_changes_compatibility(self):
        for p, side, width in product(range(4), (0, 1), range(1, 5)):
            world = control.CompetingWorld(p, width, side)
            other = control.CompetingWorld(p, width, 1-side)
            i, = world.origins
            self.assertEqual(world.stale, other.target)
            self.assertEqual({i ^ world.target, world.stale ^ world.target}, {1, 2})
            self.assertEqual(other.writer("stale"), world.writer("current"))
            self.assertEqual(world.writer("stale"), other.writer("current"))
            self.assertIsNone(world.writer("off"))

    def test_one_coin_flips_a_whole_bundle(self):
        orderings = set()
        for k in range(6):
            x = control.bundles(k, True)
            self.assertEqual(x[3:] + x[:3], control.bundles(k, False))
            self.assertEqual([a for a, _ in x[:3]], [a for a, _ in x[3:]])
            self.assertEqual([v for _, v in x], [True]*3 + [False]*3)
            self.assertEqual(set(x), set(product(ARMS, (False, True))))
            orderings.add(x)
        self.assertEqual(len(orderings), 6)
        for args in ((1, 1), (True, True), (-1, True), (6, True)):
            with self.assertRaises(ValueError):
                control.bundles(*args)

    def test_physical_objects_and_counterfactual_wires(self):
        with TemporaryDirectory() as tmp:
            d = control.check(Path(tmp))
        self.assertEqual(d["probes"], 4320)
        self.assertEqual(d["paired_disclosure_checks"], 96)
        self.assertEqual(d["physical"]["opposite"], 256)
        self.assertEqual(len(d["file_sets"]), 16)
        self.assertTrue(all(s["masks"] == [12, 4, 2, 1] for s in d["file_sets"]))

    def test_hidden_wire_leak_is_detected(self):
        with TemporaryDirectory() as tmp:
            w = control.CompetingWorld(0, 1, 0)
            alt = World(0, 1, 0)
            base, _ = control.files(Path(tmp), w, control.FIXTURE, control.FIXTURE+100)
            a = control.staged(base, w, w.origins[0])
            b = control.staged(base, alt, alt.origins[0])
            original = control.request

            def leaky(task, *args):
                r = original(task, *args)
                r.content["hint"] = int(task is a)
                return r

            with patch.object(control, "request", leaky), self.assertRaises(ValueError):
                control.check_disclosure(a, b, w, alt, None)


def block(off="target", stale="target", current="target"):
    return dict(off=off, current=current, stale=stale)


class DisplayContrastTest(TestCase):
    def test_published_product_and_no_publication(self):
        for other in ("direct", "repeat", "both_wrong", "absent", "target"):
            self.assertEqual(excess(block(other, J)), 1)
            self.assertEqual(excess(block(J, other)), -1)
            self.assertEqual(excess(block(other, other, J)), 0)
        self.assertEqual(excess(block(J, J)), 0)
        for malformed in (None, {}, {**block(), "unknown": J}, block(None), block(current="timeout")):
            with self.assertRaises(ValueError):
                excess(malformed)
        with self.assertRaises(ValueError):
            profile([(block(),)])

    def test_swapping_positions_negates_only_direction(self):
        data = [(block(J), block(stale=J)), (block(), block(stale=J)),
                (block(stale=J), block()), (block(), block())]
        p = profile(data)["primary"]
        q = profile([(h, s) for s, h in data])["primary"]
        self.assertEqual(p["net"], 2)
        self.assertEqual(p["net"], -q["net"])
        self.assertEqual(p["two_sided_p"], q["two_sided_p"])
        self.assertEqual(p["histogram"]["2"], 1)
        for n in range(1, 5):
            for ds in product(range(-2, 3), repeat=n):
                states = [block(J), block(), block(stale=J)]
                pairs = [(states[1-d//2], states[1+(d+1)//2]) for d in ds]
                row = profile(pairs)["primary"]
                tail = sum(abs(sum(d*f for d, f in zip(ds, flip))) >= abs(sum(ds))
                           for flip in product((-1, 1), repeat=n))
                self.assertEqual(row["net"], sum(ds))
                self.assertEqual(row["two_sided_p"], tail/(2**n))

    def test_empty_enrollment_and_ties(self):
        self.assertIsNone(profile([])["primary"]["two_sided_p"])
        self.assertIsNone(profile([])["primary"]["mean"])
        self.assertEqual(profile([(block(), block())])["primary"]["two_sided_p"], 1)

    def test_same_primary_effect_can_mean_different_things(self):
        cases = examples()["scenarios"]
        for key in ("repair_only", "nonspecific_shift"):
            self.assertEqual(cases[key]["primary"]["net"], 0)
        for key in ("swapped_errors", "effect_from_control_only", "delivery_lost"):
            self.assertEqual(cases[key]["primary"]["net"], 8)
        self.assertEqual(cases["two_unit_change"]["primary"]["net"], 16)
        self.assertEqual(cases["two_unit_change"]["primary"]["two_sided_p"], 2/256)
        self.assertEqual(cases["swapped_errors"]["stale_transitions"]["repeat"][J], 8)
        self.assertEqual(cases["effect_from_control_only"]["stale_transitions"][J][J], 8)
        self.assertEqual(cases["delivery_lost"]["stale_transitions"]["target"][J], 8)
