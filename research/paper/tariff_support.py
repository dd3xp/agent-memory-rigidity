"""Necessary distinctions from the published single-tariff margins alone.

Only the multi-solution panel enters. An exposed decision can return the
original answer or not. A return at the original tariff can be helpful, a
return at the revised tariff can be harmful. The two properties are subsets
of the two corresponding return sets. Tariffs are separate decisions.
"""

from itertools import product

from .evidence_units import DATA, as_csv, require
from .aggregate_review import rows
from . import price_ladders as paths

ROOT = DATA.parent / "tariff-roles"
OUTPUT = ROOT / "marginal-limits.csv"


def possibilities(n, before, after, helped, harmed):
    """All compatible (returned twice, helped then harmed) count pairs.

    Select r positions common to both return sets. At least helped-(before-r)
    helpful and harmed-(after-r) harmful positions must be in that common set.
    Place the forced subsets there with minimal overlap for the lower limit.
    Align the largest possible subsets there for the upper limit.
    """
    require(all(type(k) is int for k in (n, before, after, helped, harmed)), "Counts required")
    require(0 <= helped <= before <= n and 0 <= harmed <= after <= n, "Invalid margins")
    answers = set()
    for r in range(max(0, before + after - n), min(before, after) + 1):
        forced_help = max(0, helped - (before - r))
        forced_harm = max(0, harmed - (after - r))
        lo = max(0, forced_help + forced_harm - r)
        hi = min(r, helped, harmed)
        answers.update((r, hits) for hits in range(lo, hi + 1))
    return answers


def outcomes(before, after, helped, harmed, n, missing=0):
    """Unseen revised-price decisions can skip, return, or return at a premium."""
    require(0 <= missing <= n and harmed <= after <= n - missing, "Bad revised count")
    result = set()
    for repeats in range(missing + 1):
        for losses in range(repeats + 1):
            result.update(possibilities(n, before, after + repeats, helped, harmed + losses))
    return result


def value(row, field):
    return int(row[field])


def pilot():
    data = rows(paths.ROOT / paths.PILOT / "outcomes.csv")
    by_price = {r["schedule"]: r for r in data if r["options"] == "multiple"}
    a, b = by_price["stable"], by_price["reversed"]
    n = value(a, "pairs")
    before = value(a, "note_only_old") + value(a, "both_old")
    after = value(b, "note_only_old") + value(b, "both_old")
    # On the original tariff the workflow arm always delivers the cheapest old plan.
    # With reversed prices every off arm delivers for 22, the old answer costs 34.
    require(n == value(b, "pairs") == before == value(a, "note_best") == value(b, "off_best"),
            "Pilot no longer has the identifying price ranks")
    require(value(b, "both_deliver") == n and value(b, "both_old") == 0, "Pilot price roles")
    return dict(before=before, after=after, helped=n - value(a, "off_best"), harmed=after, n=n)


def interrupted():
    data = rows(paths.ROOT / paths.STOPPED / "execution-counts.csv")
    groups = {(r["schedule"], r["arm"], int(r["width"])): r for r in data
              if r["ledger"] == "growing" and int(r["width"]) > 1}
    before = after = n = missing = 0
    for w in (2, 3, 4):
        a, b, c, d = (groups[k, arm, w] for k, arm in
                      product(("stable", "reversed"), ("note", "off")))
        size = value(a, "planned")
        require(all(value(row, "planned") == size for row in (b, c, d)), "Incompatible plans")
        require(value(a, "n") == value(b, "n") == value(b, "optimal") == size, "Headroom")
        require(value(c, "old") == value(c, "costly_old"), "Expected an expensive return")
        require(value(c, "n") == value(d, "n") == value(d, "optimal"), "Revised margins")
        before += value(a, "old")
        after += value(c, "old")
        n += size
        missing += size - value(c, "n")
    # Only the old-plan choice frequencies affect the return limits. The original
    # off decisions rule out strict reversals, even without matching missing calls.
    return dict(before=before, after=after, helped=0, harmed=after, n=n, missing=missing)


def exchange(start):
    data = rows(paths.ROOT / paths.EXCHANGE / "actions.csv")
    index = {(r["prices"], r["arm"]): r for r in data if r["width"] == "multiple"}
    n = value(index["stable", "off"], "n")
    returns = []
    for period in ("stable", "changed"):
        high = (start == 34) == (period == "stable")
        arm = index[period, "costly_history" if high else "cheap_history"]
        ref = index[period, "off"]
        require(value(arm, "delivered") == n == value(ref, "optimal"), "Unexpected headroom")
        returns.append(value(arm, "costly_anchor" if high else "optimal"))
    return dict(before=returns[0], after=returns[1], helped=0,
                harmed=returns[1] if start == 22 else 0, n=n)


def derive():
    inputs = {"v44": pilot(), "v45": interrupted(),
              "v46_from22": exchange(22), "v46_from34": exchange(34)}
    return {key: outcomes(**item) for key, item in inputs.items()}


def limits():
    return as_csv([dict(source=key, repeated=r, strict=hits)
                   for key, pairs in derive().items() for r, hits in sorted(pairs)])


def check():
    require(OUTPUT.read_text(encoding="utf-8") == limits(), "Different marginal support")
    observed = {row["source"]: row for row in rows(ROOT / "persistence.csv")
                if row["panel"] == "multiple"}
    intervals = {row["metric"]: row for row in rows(ROOT / "bounds.csv")
                 if row["panel"] == "multiple" and row["direction"] == "repeat"}
    for key, support in derive().items():
        r = observed[key]
        both = value(r, "both")
        strict = sum(value(r, field) for field in ("rescue_to_premium", "saving_to_premium",
                                                     "rescue_to_failure", "saving_to_failure"))
        if key == "v45":
            require(value(intervals["both"], "minimum") >= both and strict == 0, "Observation")
            for k in ("minimum", "maximum"):
                require((value(intervals["both"], k), strict) in support, "Missingness bounds")
        else:
            require((both, strict) in support, "Outside released tariff margins")


if __name__ == "__main__":
    check()
    print(limits(), end="")
