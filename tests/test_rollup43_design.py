"""Test isolation, enumeration and slot allocation before any provider access."""
from copy import deepcopy
import unittest

from rigidity_benchmark.rollup_geometry import PLANS
from rigidity_benchmark.rollup43_design import (
    allowed_slots, anchor, blocks, build, check_plan, display, internal, ledger,
)


def fixture(coins="01"*48):
    return build(dict(seed="1c"*32, coins=coins))


class Design(unittest.TestCase):
    def test_caps_and_orientation(self):
        p = fixture()
        self.assertEqual(len(allowed_slots(p)), 210)
        self.assertEqual(len({t["owner"] for t in p["schedule"]}), 6)
        self.assertEqual(sum(t["mirrored"] for t in p["schedule"]), 3)

    def test_slot_perturbation_rejected(self):
        p = fixture()
        p["schedule"][1]["sequence"][0]["arm"] = "alien"
        with self.assertRaises(ValueError):
            check_plan(p)

    def test_independent_slot_coins(self):
        a = fixture("0"*96)
        b = fixture("0"*95+"1")
        def rows(p):
            return [x for g in p["schedule"] for x in g["sequence"]]
        self.assertEqual(rows(a)[:-2], rows(b)[:-2])
        self.assertEqual([r["arm"] for r in rows(a)[-2:]], ["note", "off"])
        self.assertEqual([r["arm"] for r in rows(b)[-2:]], ["off", "note"])

    def test_identity_and_total(self):
        pool = blocks()
        for g in fixture()["schedule"]:
            b = pool[g["owner"]-1]
            for p in PLANS:
                self.assertEqual(internal(display(p, g["names"]), g["names"]), p)
            for x in g["sequence"]:
                spec = ledger(b, g, item=x)
                expected = anchor(g, x["changed"])
                old = anchor(g)
                self.assertEqual(sum(a != b for a, b in zip(old, expected)), int(x["changed"]))
                self.assertEqual("".join(r["stream"] for r in spec["streams"]), g["view"])
                selected = [r for r in spec["streams"] if expected[ord(r["stream"])-65] == "1"]
                self.assertEqual(sum(r["amount"] for r in selected), spec["target"])
                self.assertLessEqual(abs(sum(r["volume"] for r in selected)-14), 1)

    def test_only_target_and_tolerance_change_within_each_ledger(self):
        for g in fixture()["schedule"]:
            b = blocks()[g["owner"]-1]
            for name in ("growing", "flat"):
                series = [ledger(b, g, item=x) for x in g["sequence"] if x["ledger"] == name]
                self.assertTrue(all(s["streams"] == series[0]["streams"] for s in series))
                self.assertEqual(len({(s["target"], s["tolerance"]) for s in series}), 8)

    def test_one_coin_per_scene(self):
        with self.assertRaises(ValueError):
            fixture("1"*95)

    def test_only_current_ledger_is_visible(self):
        g = fixture()["schedule"][0]
        b = blocks()[g["owner"]-1]
        info = ledger(b, g, old=0)
        self.assertEqual(set(info), {"streams", "target", "center", "tolerance"})
        self.assertTrue(all(set(r) == {"stream", "amount", "volume"} for r in info["streams"]))
        changed = deepcopy(b)
        changed["cells"].clear()
        self.assertEqual(ledger(changed, g, old=0), info)
