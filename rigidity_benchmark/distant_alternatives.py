"""Offline paired roll-ups with identical two-edit neighborhoods at both anchors."""
from collections import Counter, defaultdict
from itertools import combinations, product
import json

OLD, FIRST, SECOND = (frozenset(p) for p in ("ABF", "CDG", "DEG"))
STEPS = range(4)
FLAGS = (False, True)


def build(step, changed, mirror, exchange, spread, *, degree=2):
    """Keep the first seven rows fixed and exchange two other volumes per step."""
    if step not in STEPS or degree not in (1, 2, 3):
        raise ValueError("Unsupported geometry")
    origin, unit = 110, 5
    size = degree+3
    sign = -1 if mirror else 1
    tie = -1 if mirror != exchange else 1
    offsets = [unit*i for i in (2, 0, -tie, -2, tie, -5, 5)]
    x = [(1-16)*unit+i for i in (-1, 0, 1)] + [(1+16)*unit+i for i in range(-1, degree-1)]
    y = [(1-8)*unit+i for i in (-1, 0, 1)] + [(1+8)*unit+i for i in range(-1, degree-1)]
    for i in range(step):
        x[i], y[i] = y[i], x[i]
    amounts = [17]*5 + [25]*2 + [18]*size + [24]*size
    rates = [-2, -1, 0, 1, 0, 0, 2]
    branch = [1+int(spread)]*3 + [1]*degree
    rates += branch + [-p for p in branch]
    rows = []
    for j, (a, off, p) in enumerate(zip(amounts, offsets+x+y, rates, strict=True)):
        delta = -p if changed else p
        rows.append(dict(stream=chr(65+j), amount=a, volume=origin+sign*off,
                         prices=(4-delta, 4+delta)))
    return dict(streams=rows, target=59, center=3*origin, tolerance=3*unit+2)


def plans(job, *, check_volume=True):
    rows = job["streams"]
    if not (2*max(r["amount"] for r in rows) < job["target"] <
            4*min(r["amount"] for r in rows)):
        raise ValueError("Three-row reduction is unsafe")
    base = sum(r["prices"][0] for r in rows)
    for chosen in combinations(rows, 3):
        if sum(r["amount"] for r in chosen) != job["target"]:
            continue
        volume = sum(r["volume"] for r in chosen)
        if check_volume and abs(volume-job["center"]) > job["tolerance"]:
            continue
        cost = base + sum(r["prices"][1]-r["prices"][0] for r in chosen)
        yield frozenset(r["stream"] for r in chosen), cost


def minima(prices):
    floor = min(prices.values())
    return {p for p, cost in prices.items() if cost == floor}


def neighborhood(prices, anchor):
    return {p: v for p, v in prices.items() if len(p ^ anchor) <= 2}


def histogram(prices):
    return dict(sorted(Counter(prices.values()).items()))


def validate(degree):
    summaries = {}
    buckets = defaultdict(Counter)
    for spread, changed, mirror, exchange in product(FLAGS, repeat=4):
        previous = before = None
        best = SECOND if mirror != exchange else FIRST
        for step in STEPS:
            job = build(step, changed, mirror, exchange, spread, degree=degree)
            rows = job["streams"]
            prices = dict(plans(job))
            midpoint = 4*len(rows)
            volumes = sorted(r["volume"] for r in rows)
            if len(set(volumes)) != len(rows) or min(volumes) < 1:
                raise ValueError("Repeated or invalid volume")
            width = 4+8*degree*step
            if (len(prices) != width or minima(prices) != {best if changed else OLD}
                    or min(prices.values()) != midpoint-6 or max(prices.values()) != midpoint+6
                    or prices[OLD] != midpoint+(6 if changed else -6)
                    or prices[best] != midpoint+(-6 if changed else 6)):
                raise ValueError("Anchor drift")
            if changed:
                if minima(dict(plans(job, check_volume=False))) != {FIRST, SECOND}:
                    raise ValueError("Changed-price clue")
                for row in rows:
                    buckets[spread, step, row["stream"], row["volume"]][best] += 1
            if previous is not None:
                if not previous.items() < prices.items():
                    raise ValueError("Lost a prior option")
                for anchor in [OLD, best]:
                    if neighborhood(previous, anchor) != neighborhood(prices, anchor):
                        raise ValueError("New near option")
                difference = [i for i, (r, s) in enumerate(zip(rows, before, strict=True)) if r != s]
                if (len(difference) != 2 or volumes != sorted(r["volume"] for r in before)
                        or any(r[k] != s[k] for r, s in zip(rows, before, strict=True)
                               for k in ("stream", "amount", "prices"))):
                    raise ValueError("Not a single volume swap")
            name = "spread" if spread else "central"
            ref = summaries.setdefault(name, {}).setdefault(width, histogram(prices))
            if histogram(prices) != ref:
                raise ValueError("Different price distribution")
            previous, before = prices, rows
    if any(c[FIRST] != c[SECOND] for c in buckets.values()):
        raise ValueError("Single-row disclosure")
    return dict(rows=7+2*(3+degree), histograms=summaries, checks=len(buckets),
                widths=sorted(summaries["central"]), jobs=64)


def study():
    return dict(model_calls=0, observed_outcomes=0, prototype_only=True,
                primary_example=validate(2), size_variants=[validate(1), validate(3)])


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, sort_keys=True))
