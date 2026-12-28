"""Descriptive v66 profiles across independently presented orders of one history.

All eight delivered decisions are required for a full profile. There is no
fit, nearest-strategy assignment, selection of histories or additional test.
"""

from collections import Counter

from .rollup_key_invoice import ARMS, GRID, check, rebuild


def _predictions():
    # A and B are physical row triples. Price, old name and old field
    # select these triples independently. In this layout a cheap stream
    # vector typed as fields is admissible precisely when it selects the
    # practice letters by stream. Otherwise the stated fallback converts it.
    price, name, key = (tuple(1-2*c[i] for c in GRID) for i in range(3))
    fallback = tuple(k if p == n else p for p, n, k in zip(price, name, key, strict=True))
    return dict(cheap=price, name=name, key=key, convert_if_infeasible=fallback,
                numeric_a=(1,)*8, numeric_b=(-1,)*8)


PROFILES = _predictions()
PRICES = ("original", "repriced")
PAIRS = (("procedure", "facts"), ("procedure", "awm_rule"), ("awm_rule", "facts"))


def _complete(book):
    return all(x.role for x in book)


def _gaps(book, expected):
    return sum(x.role != y for x, y in zip(book, expected, strict=True))


def _contingency(matches, left, right):
    counts = Counter(matches)
    return {"both": counts[True, True], left+"_only": counts[True, False],
            right+"_only": counts[False, True], "neither": counts[False, False]}


def _arm(books):
    full = [row for row in books if _complete(row)]
    prices = {}
    for i, price in enumerate(PRICES):
        positions = slice(4*i, 4*i+4)
        delivered = [row[positions] for row in books if _complete(row[positions])]
        # The patterns can overlap at one price. For example, A is optimal
        # on all original orders. Never sum these as disjoint populations.
        counts = {k: sum(not _gaps(row, target[positions]) for row in delivered)
                  for k, target in PROFILES.items()}
        prices[price] = dict(complete=len(delivered), matches=counts)
    profiles = {}
    for name, expected in PROFILES.items():
        gaps = Counter(_gaps(row, expected) for row in full)
        matched = [(not _gaps(row[:4], expected[:4]), not _gaps(row[4:], expected[4:])) for row in full]
        counts = _contingency(matched, *PRICES)
        check(counts["both"] == gaps[0], "Inconsistent eight-cell match")
        profiles[name] = dict(counts, disagreements=[gaps[i] for i in range(9)])
    others = len(full)-sum(t["both"] for t in profiles.values())
    check(others >= 0 and len(set(PROFILES.values())) == len(PROFILES), "Overlapping full profiles")
    # The rule that never translates can reject an otherwise valid plan.
    # Include submitted rejections here, even if the history is incomplete.
    submitted = [row for row in books if all(x.fields is not None for x in row)]
    return dict(complete=len(full), incomplete=len(books)-len(full), other_complete=others,
                all_submitted=len(submitted), all_untranslated=sum(all(x.untranslated for x in row)
                                                                   for row in submitted),
                prices=prices, profiles=profiles)


def _pair(books, focus, reference):
    pairs = [(h[focus], h[reference]) for h in books if _complete(h[focus]) and _complete(h[reference])]
    matches = {}
    for name, expected in PROFILES.items():
        joint = [(not _gaps(x, expected), not _gaps(y, expected)) for x, y in pairs]
        matches[name] = _contingency(joint, "focus", "reference")
    return dict(joint=len(pairs), omitted=len(books)-len(pairs), matches=matches)


def summarize(groups, seed, rows):
    """Exact profile counts from the authenticated roster. Emit no individual records."""
    books = rebuild(groups, seed, rows)
    return dict(histories=len(books),
                conditions={a: _arm([h[a] for h in books]) for a in ARMS},
                comparisons={a+"_vs_"+b: _pair(books, a, b) for a, b in PAIRS})
