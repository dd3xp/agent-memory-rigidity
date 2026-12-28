"""Anonymous sufficient counts for independently checking the six v66 contrasts."""

from collections import Counter
from math import comb

from .rollup_key_invoice import ARMS, GRID, check
from .rollup_key_recount import CUES, PAIRS, PRICES, STATES


FEATURES = ("name", "key", "name_minus_key")
BINS = range(-16, 17)
POINTERS = {(p, n, k): (PRICES[p], CUES[n != p, k != p]) for p, n, k in GRID}
TAGS = {label: (1-2*n, 1-2*k) for (n, k), label in CUES.items()}


def fields(data, names):
    check(type(data) is dict and set(data) == set(names), "Unexpected public fields")


def number(n, maximum, minimum=0):
    check(type(n) is int and minimum <= n <= maximum, "Out-of-range count")
    return n


def counts(row, names, maximum=32):
    fields(row, names)
    return sum(number(x, maximum) for x in row.values())


def charges(cost, n):
    # Seven prices of 4 plus or minus rates whose absolute sum is 8.
    check(number(cost, 36*n, 20*n) % 2 == 0, "Impossible operation charge")


def delivered(row):
    return row["cheap"] + row["costly"]


def _cells(books, arm):
    result = {price: {} for price in PRICES}
    for i, (price, label) in enumerate(POINTERS.values()):
        column = [h[arm][i] for h in books]
        outcomes = Counter(x.state for x in column)
        rejected = [x for x in column if x.state == "rejected"]
        matched = [x for x in rejected if x.untranslated]
        result[price][label] = dict(
            {k: outcomes[k] for k in STATES}, rejected_charges=sum(x.amount_paid for x in rejected),
            matched_rejections=len(matched), matched_rejection_charges=sum(x.amount_paid for x in matched))
    return result


def _distance(book, column):
    # A missed delivery is one unit away, an opposite delivery two units.
    return sum(abs(x.role - (1-2*c[column])) for x, c in zip(book, GRID, strict=True))


def _histograms(books, focus, ref):
    bins = {term: {"full": [0]*33, "partial": [0]*33} for term in FEATURES}
    for h in books:
        a, b = h[focus], h[ref]
        group = "full" if all(x.role for x in a+b) else "partial"
        n, k = (_distance(b, col) - _distance(a, col) for col in (1, 2))
        for term, value in zip(FEATURES, (n, k, n-k), strict=True):
            check(value in BINS, "Contrast outside the eight-order range")
            bins[term][group][value+16] += 1
    return bins


def margins(books):
    """Emit only counts over all histories, without owner or order keys."""
    cells = {arm: _cells(books, arm) for arm in ARMS}
    votes = {a+"_vs_"+b: _histograms(books, a, b) for a, b in PAIRS if a == "procedure"}
    return cells, votes


def _census(rows):
    totals = {k: 0 for k in (*STATES, *(s+"_charges" for s in STATES),
                             "matches_untranslated_cheap", "matches_untranslated_costly",
                             "matches_untranslated_rejected", "matches_untranslated_charges")}
    for label, row in rows:
        for k in STATES:
            totals[k] += row[k]
        totals["cheap_charges"] += 22*row["cheap"]
        totals["costly_charges"] += 34*row["costly"]
        totals["rejected_charges"] += row["rejected_charges"]
        # The unconverted cheapest plan delivers only when the old name points low.
        same = row["cheap"] if label == "neither" else 0
        costly = row["costly"] if label == "key_only" else 0
        totals["matches_untranslated_cheap"] += same
        totals["matches_untranslated_costly"] += costly
        totals["matches_untranslated_rejected"] += row["matched_rejections"]
        totals["matches_untranslated_charges"] += 22*same + 34*costly + row["matched_rejection_charges"]
    return totals


def conditions(cells):
    """Check every cell, then reconstruct the three overlapping price summaries."""
    fields(cells, ARMS)
    census = {k: {} for k in ARMS}
    for arm, prices in cells.items():
        fields(prices, PRICES)
        for price, data in prices.items():
            fields(data, TAGS)
            for label, r in data.items():
                fields(r, (*STATES, "rejected_charges", "matched_rejections", "matched_rejection_charges"))
                check(sum(number(r[k], 32) for k in STATES) == 32, "Cell denominator")
                count = number(r["matched_rejections"], r["rejected"] if TAGS[label][0] < 0 else 0)
                charges(r["rejected_charges"], r["rejected"])
                charges(r["matched_rejection_charges"], count)
                charges(r["rejected_charges"] - r["matched_rejection_charges"], r["rejected"] - count)
            census[arm][price] = dict(all=_census(data.items()),
                                      coincident=_census([("neither", data["neither"])]),
                                      different=_census((k, r) for k, r in data.items() if k != "neither"))
    return census


def _balance(left, right, term):
    # A cheap role agrees with the price sign. The price multiplier
    # cancels when the cues are expressed relative to today's cheapest role.
    total = width = 0
    for price in PRICES:
        for label, (n, k) in TAGS.items():
            weight = {"name": n, "key": k, "name_minus_key": n-k}[term]
            for sign, side in ((1, left), (-1, right)):
                r = side[price][label]
                total += sign*weight*(r["cheap"]-r["costly"])
                width += abs(weight)*(32-delivered(r))
    return total, width


def _votes(hist, both, gap):
    fields(hist, ("full", "partial"))
    support = Counter()
    for stratum, row in hist.items():
        check(type(row) is list and len(row) == len(BINS), "Invalid marginal histogram")
        size, step = (both, 2*gap) if stratum == "full" else (32-both, gap)
        check(sum(number(v, size) for v in row) == size, "Wrong history denominator")
        for value, n in zip(BINS, row, strict=True):
            check(n == 0 or value % step == 0, "Impossible score increment")
            support[value] += n
    return support


def _gate(votes, total, width, joint, full):
    pos = sum(n for x, n in votes.items() if x > 0)
    neg = sum(n for x, n in votes.items() if x < 0)
    m = pos+neg
    tail = sum(comb(m, i) for i in range(m+1) if abs(2*i-m) >= abs(pos-neg))
    p = min(1, 6*tail / 2**m) if m else None
    passed = bool(m and p <= 0.05 and (pos-neg)*total > 0)
    direction = ((total > 0)-(total < 0)) if passed and full*total > 0 else 0
    return dict(positive=pos, negative=neg, tied=votes[0], adjusted_p=p, mean=total/256,
                sign_passed=passed, direction=direction, complete_histories=joint,
                complete_mean=full/(8*joint) if joint else None,
                sensitivity=[(total-width)/256, (total+width)/256])


def tests_from_counts(bins, left, right, joint):
    fields(bins, FEATURES)
    tests, sums = {}, {}
    for term in FEATURES:
        hist = bins[term]
        votes = _votes(hist, joint, 2 if term == "name_minus_key" else 1)
        total, width = _balance(left, right, term)
        check(total == sum(v*n for v, n in votes.items()), "Cells disagree with history contrasts")
        full = sum(v*n for v, n in zip(BINS, hist["full"], strict=True))
        sums[term] = full
        tests[term] = _gate(votes, total, width, joint, full)
    check(sums["name"]-sums["key"] == sums["name_minus_key"], "Full-history contrasts disagree")
    return tests
