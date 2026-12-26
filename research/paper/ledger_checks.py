"""Which edit opportunities follow from existing totals, without individual actions?"""

from itertools import combinations, product

from .ledger_edits import design, ladder, require, savings

WIDTHS = (2, 3, 4)
PAIRS = tuple(combinations(range(3), 2))
KEYS = ("losses", "excess", "improve3", "optimal3", "save3", "save4", "save5", "save6", "save7")


def count(rows):
    """Aggregate over the observed, accepted plans. None denotes an unseen pair."""
    curves = [curve for row in rows for curve in row if curve is not None and curve[-1]]
    require(all(max(c[:3]) == 0 for c in curves), "Possible saving within two edits")
    return (len(curves), sum(c[-1] for c in curves), sum(c[3] > 0 for c in curves),
            sum(c[3] == c[-1] for c in curves),
            *(sum(c[k] for c in curves) for k in range(3, 8)))


def opportunities(label, menus):
    out = []
    for w, column in zip(WIDTHS, zip(*menus, strict=True), strict=True):
        props = [design(m) for m in column]
        require(min(x["separation"] for x in props) >= 3, "A close feasible pair exists")
        row = dict(panel=label, width=w, menus=len(props),
                   min_distance=min(x["separation"] for x in props),
                   max_to_best=max(x["direct"] for x in props))
        for key in ("extras", "on_shortest", "closer", "any3", "best3", "save3"):
            row[key] = sum(x[key] for x in props)
        out.append(row)
    return out


def totals(points):
    gaps = [c[-1] for c in points if c is not None]
    return (len(gaps), gaps.count(12), sum(0 < n < 12 for n in gaps), sum(gaps))


def candidates(column, target):
    """Enumerate every allowable assignment without fixing which menus went unobserved."""
    n, old, middle, gap = target
    require(0 <= old + middle <= n <= len(column) and min(old, middle, gap) >= 0,
            "Impossible counts")
    choices = []
    for menu in column:
        options = set()
        for plan in menu:
            c = savings(menu, plan)
            loss = c[-1]
            if (loss == 12 and old) or (loss == 0 and n > old + middle) or (0 < loss < 12 and middle):
                options.add(c)
        if n < len(column):
            options.add(None)
        choices.append(options)
    return [p for p in product(*choices) if totals(p) == tuple(target)]


def transition(points, i, j):
    diffs = [(row[i][-1], row[j][-1]) for row in points]
    both = sum(x == y == 12 for x, y in diffs)
    up = sum(y > x for x, y in diffs)
    down = sum(y < x for x, y in diffs)
    enter = sum(x < 12 == y for x, y in diffs)
    leave = sum(x == 12 > y for x, y in diffs)
    return (len(diffs), both, enter, leave, len(diffs) - both - enter - leave,
            up, down, len(diffs) - up - down, sum(y - x for x, y in diffs))


def consistent(rows, panel):
    """Cross-width summaries use histories present at all three widths."""
    common = [r for r in rows if None not in r]
    for i, target in enumerate(panel["common"]):
        if totals(r[i] for r in common) != tuple(target):
            return False
    return all(transition(common, i, j) == tuple(target)
               for (i, j), target in zip(PAIRS, panel["transitions"], strict=True))


def enumerate_panels(menus, panel):
    """Attainable joint vectors, conditional on the specified aggregate inputs only."""
    require(len(menus) == 6 and all(len(row) == 3 for row in menus), "Expected six ladders")
    require(all(len(panel[k]) == 3 for k in ("available", "common", "transitions")),
            "Missing width or comparison")
    choices = [candidates(column, target) for column, target in
               zip(zip(*menus, strict=True), panel["available"], strict=True)]
    marginal, linked, by_saving = set(), set(), {}
    for assignment in product(*choices):
        rows = list(zip(*assignment, strict=True))
        value = count(rows)
        marginal.add(value)
        if consistent(rows, panel):
            linked.add(value)
            positions = by_saving.setdefault(value[KEYS.index("save3")], [set() for _ in range(18)])
            for i, point in enumerate(c for row in rows for c in row):
                positions[i].add(None if point is None else point[-1])
    require(linked, "No simultaneous assignment matches the released summaries")
    return {"widths": marginal, "with_transitions": linked}, disclosure(by_saving)


def disclosure(by_saving):
    """Worst-case extra exact menu prices/missing statuses from one more public sum."""
    groups = list(by_saving.values())
    prior = [set.union(*items) for items in zip(*groups, strict=True)]
    fixed = sum(len(v) == 1 for v in prior)
    increases = [sum(len(v) == 1 for v in positions) - fixed for positions in groups]
    return dict(positions=len(prior), fixed_before=fixed, possible_sums=len(groups),
                fewest_extra=min(increases), most_extra=max(increases))


def analyze(inputs, observed=None):
    """Check full-vector compatibility. Marginal ranges cannot be combined freely."""
    if observed is not None:
        require(set(observed) == set(inputs), "Observed panels disagree")
    offered, limits, linkage = [], [], []
    for label, panel in sorted(inputs.items()):
        menus = [ladder(block, False) for block in panel["sheets"]]
        offered.extend(opportunities(label, menus))
        support, risk = enumerate_panels(menus, panel)
        linkage.append(dict(panel=label, **risk))
        for scope, values in support.items():
            if observed is not None:
                require(tuple(observed[label]) in values, "Claim incompatible with margins")
            for k, key in enumerate(KEYS):
                vals = sorted({v[k] for v in values})
                limits.append(dict(panel=label, scope=scope, metric=key, minimum=vals[0],
                                   maximum=vals[-1], distinct=len(vals),
                                   attainable=" ".join(map(str, vals))))
    return offered, limits, linkage
