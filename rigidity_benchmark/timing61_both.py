"""Which histories take the best next action at both prices? No individual exports."""

from itertools import permutations

from . import timing61_bill as bill
from .timing61_score import paired


YES, NO, ABSENT = range(3)
FLOORS = {"free": (60, 60), "assigned": (64, 68)}


def require(condition):
    if not condition:
        raise ValueError("Inconsistent two-price choices or margins")


def grid(rows):
    counts = [[0]*3 for _ in range(3)]
    for facts, procedure in rows:
        counts[facts][procedure] += 1
    return counts


def triple(counts):
    return counts[YES][NO], counts[NO][YES], counts[YES][YES]


def expand(matrix, start):
    labels = bill.labels_for(start)
    require(matrix["labels"] == labels)
    counts = matrix["counts"]
    n = len(labels)
    require(len(counts) == n and all(len(row) == n for row in counts))
    require(all(type(v) is int and v >= 0 for row in counts for v in row))
    require(0 < sum(map(sum, counts)) <= 8)
    return tuple((i, j) for i, row in enumerate(counts) for j, count in enumerate(row)
                 for _ in range(count))


def direction(row, missing):
    fact, proc = row
    if missing in row:
        return None
    return int((fact, proc) == (0, 1)) - int((fact, proc) == (1, 0))


def category(pair, start):
    missing = len(bill.labels_for(start))-1
    best = (0, int(start == "assigned"))
    return ABSENT if missing in pair else YES if pair == best else NO


def optimal(low, high, start):
    return tuple(category(pair, start) for pair in zip(low, high, strict=True))


def _tables(start, choices, signs):
    """Keep both within-price matrices and the original signed writer summary.

    Order at the first price is immaterial. Every feasible join is represented
    by at least one permutation of the second price. Nothing is probability
    weighted and duplicate aggregate outcomes count once.
    """
    require(start in FLOORS)
    low, high = (expand(choices[str(t)], start) for t in bill.D)
    require(len(low) == len(high))
    missing = len(bill.labels_for(start))-1
    expected = signs["choices"]
    result = set()
    lo = tuple(direction(row, missing) for row in low)
    hi = {row: direction(row, missing) for row in high}
    for other in set(permutations(high)):
        totals = [x + hi[y] for x, y in zip(lo, other, strict=True)
                  if x is not None and hi[y] is not None]
        if len(low)-len(totals) != signs["incomplete_choices"]:
            continue
        if (sum(totals) != expected["net"] or totals.count(0) != expected["zero"]
                or sum(z > 0 for z in totals) != expected["positive"]
                or sum(z < 0 for z in totals) != expected["negative"]):
            continue
        table = grid(optimal(x, y, start) for x, y in zip(low, other, strict=True))
        result.add(tuple(map(tuple, table)))
    require(result)
    return result


def possible(start, choices, signs):
    return sorted({triple(t) for t in _tables(start, choices, signs)})


def assess(start, outcomes, measurements):
    opening, delivery = [], []
    for arm in bill.ARMS:
        cases = [outcomes[start, t][arm] for t in bill.D]
        scores = [measurements[f"{start}-{t}"][arm] for t in bill.D]
        use_check = "inspect_second" if start == "assigned" else "inspect_first"
        second = "waive" if start == "assigned" else use_check
        direct = (ABSENT if not all(s["entered"] for s in scores)
                  else YES if scores[0][use_check] and scores[1][second] else NO)
        idx = tuple(bill.labels_for(start).index(bill.label(o, start)) for o in cases)
        require(category(idx, start) == direct)
        opening.append(direct)
        done = all(o["delivered"] for o in cases)
        cheap = tuple(sum(o["paid"]) for o in cases) == FLOORS[start]
        require((done and cheap) == all(s["optimum"] for s in scores))
        require(not (done and cheap) or direct == YES)
        require(not done or direct != ABSENT)
        delivery.append(ABSENT if not done else YES if cheap else NO)
    return opening, delivery


def mask(start, margins, primary, observed):
    tables = _tables(start, margins[start]["choices"], primary["screenings"][start])
    require(tuple(map(tuple, observed)) in tables)
    cases = sorted({triple(t) for t in tables})
    return dict(facts_only_procedure_only_both=[list(t) for t in cases],
                net=sorted({p-f for f, p, _ in cases}))


def verify(result, margins, primary):
    """Check only what is recoverable from aggregates, never impute a join."""
    bill.verify_table(margins, primary)
    n = primary["retained"]
    require(result["histories"] == n)
    for start in bill.STARTS:
        data = result[start]
        a, b = data["first"], data["final"]
        require(data["masked"] == mask(start, margins, primary, a))
        for table in (a, b, *[data["followthrough"][arm] for arm in bill.ARMS]):
            require(len(table) == 3 and all(len(line) == 3 for line in table))
            require(all(type(x) is int and x >= 0 for line in table for x in line))
            require(sum(map(sum, table)) == n)
        require(sum(sum(line[:2]) for line in b[:2]) == margins[start]["complete"])
        require(sum(sum(line[:2]) for line in a[:2]) ==
                n-primary["screenings"][start]["incomplete_choices"])
        for i, arm in enumerate(bill.ARMS):
            cross = data["followthrough"][arm]
            require(cross[NO][YES] == 0 and cross[ABSENT][ABSENT] == sum(cross[ABSENT]))
            for t, obs in ((a, cross), (b, list(zip(*cross, strict=True)))):
                side = t if i == 0 else list(zip(*t, strict=True))
                require(list(map(sum, side)) == list(map(sum, obs)))
    return True


def aggregate(plan, report, primary, margins):
    groups = list(bill.writer_groups(plan, report))
    scores = list(paired(plan, report))
    require(len(groups) == len(scores) == primary["retained"])
    if len(groups) < 2:
        return None
    out = dict(histories=len(groups))
    for start in bill.STARTS:
        pairs = [assess(start, group, row) for group, row in zip(groups, scores, strict=True)]
        first, final = zip(*pairs, strict=True)
        cross = {arm: grid((x[i], y[i]) for x, y in pairs)
                 for i, arm in enumerate(bill.ARMS)}
        out[start] = dict(first=grid(first), final=grid(final), followthrough=cross,
                          masked=mask(start, margins, primary, grid(first)))
    verify(out, margins, primary)
    return out
