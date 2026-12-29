"""Check the analytic intersection against anonymous four-set enumeration."""
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
from unittest import TestCase

from research.paper import name_tradeoff as nt


def partitions(n):
    """The four counts are neither, X alone, V alone and both."""
    for a, b, c in product(range(n+1), repeat=3):
        if a+b+c <= n:
            yield a, b, c, n-a-b-c


def enumerate_counts(stats):
    """Partition the union by membership in Y and U. No schedule or identifiers."""
    x, y, u, v = stats["sizes"]
    both = stats["yu"]
    groups = [stats["union"]-y-u+both, y-both, u-both, both]
    result = set()
    for rows in product(*(partitions(n) for n in groups)):
        if rows[0][0] or rows[3][3] != stats["intersection"]:
            continue
        if sum(r[3] for r in rows) != stats["xv"]:
            continue
        xs = [r[1]+r[3] for r in rows]
        vs = [r[2]+r[3] for r in rows]
        if sum(xs) != x or sum(vs) != v or sum(xs[1:]) != stats["x_in_y_or_u"]:
            continue
        moved = xs[0] + xs[1] + groups[2] - xs[2] + groups[3] - xs[3]
        moved += vs[0] + vs[2] + groups[1] - vs[1] + groups[3] - vs[3]
        if moved == stats["row_flips"]:
            result.add(xs[1] + xs[3])
    return result


class NameTradeoffTest(TestCase):
    def test_public_margins(self):
        counts = nt.evidence()
        self.assertEqual(counts["sizes"], [11, 6, 8, 5])
        self.assertEqual((counts["union"], counts["intersection"]), (15, 3))
        self.assertEqual((counts["xv"], counts["yu"], counts["x_in_y_or_u"]), (4, 3, 8))
        self.assertEqual(counts["row_flips"], 12)
        self.assertEqual(nt.overlaps(counts), [5, 6])
        self.assertEqual(enumerate_counts(counts), set(nt.overlaps(counts)))

    def test_scope_conditions(self):
        for invalid in (dict(yu=4), dict(union=16), dict(row_flips=11)):
            with self.assertRaises(ValueError):
                nt.overlaps(dict(nt.evidence(), **invalid))

    def test_price_share_and_reanswers(self):
        report = nt.calculate()
        mix = report["retest_from_original_display"]
        self.assertEqual(mix["renamed_equal_counts_saved"], [0, 60])
        self.assertEqual(mix["moved_repriced_saved"], [-24, 36])
        self.assertEqual(mix["renamed_break_even_changed_share"], ["6/17", "1/2"])
        thresholds = set()
        for alt in product((0, 1), repeat=5):
            earlier = 6 + sum(alt)
            p = Fraction(6, 6+earlier)
            self.assertEqual(p*12*earlier - (1-p)*72, 0)
            thresholds.add(p)
        self.assertEqual([str(min(thresholds)), str(max(thresholds))],
                         mix["renamed_break_even_changed_share"])

    def test_snapshot(self):
        path = Path(nt.__file__).with_name("name-tradeoff.json")
        self.assertEqual(json.loads(path.read_bytes()), nt.calculate())
