"""Second calculation using original proposals, independent slopes and explicit missing cases."""
from fractions import Fraction
from itertools import combinations, product


def six_differences(gaps):
    """Slope per 16 solutions, via all pairwise distances across equally spaced widths."""
    if len(gaps) != 4:
        raise ValueError("Four matched widths required")
    pairs = list(combinations(range(4), 2))
    return Fraction(sum((j-i)*(gaps[j]-gaps[i]) for i, j in pairs),
                    sum((j-i)**2 for i, j in pairs))


def bounds(values):
    """Enumerate nonadmission and all attainable slopes for each lost acquisition."""
    if not values:
        return None
    possible = {six_differences(d) for d in product((-1, 0, 1), repeat=4)}
    candidates = []
    for extra in range(3):
        means, margins = [], []
        for completion in product(possible, repeat=extra):
            v = list(values)+list(completion)
            means.append(sum(v)/len(v))
            margins.append(sum((x > 0)-(x < 0) for x in v))
        candidates.append(dict(extra=extra, low=float(min(means)), high=float(max(means)),
                               signs=[min(margins), max(margins)]))
    return dict(scenarios=candidates, low=min(r["low"] for r in candidates),
                high=max(r["high"] for r in candidates),
                sign_margin=[min(r["signs"][0] for r in candidates), max(r["signs"][1] for r in candidates)])


def verify_panel(counts, gaps, branch):
    n = len(gaps)
    net = [sum(d[i] for d in gaps) for i in range(4)]
    values = [six_differences(d) for d in gaps]
    leave = [(sum(values)-x)/(n-1) for x in values] if n > 1 else []
    stats = dict(n=n, total=int(10*sum(values)), positive=sum(x > 0 for x in values),
                 negative=sum(x < 0 for x in values), tied=values.count(0),
                 mean_slope=float(sum(values)/n) if n else None,
                 drop_one_mean_range=[float(min(leave)), float(max(leave))] if leave else None)
    if counts["net_old"] != net or counts["slope"] != stats:
        raise ValueError("Independent slope mismatch")
    if branch is not None and branch != bounds(values):
        raise ValueError("Missing-history bounds mismatch")
    return values


def check(report, counts):
    """Compare directly to each writer's successful practice plan, without an oracle."""
    if counts["primary"] is not None or not counts["descriptive_only"]:
        raise ValueError("No primary test on the continuation")
    accepted = {}
    for h in report["histories"]:
        plans = {a["plan"] for a in h["old"] if a["delivered"]}
        if plans and h["note"]:
            if len(plans) != 1 or None in plans or h["owner"] in accepted:
                raise ValueError("Expected exactly one successful reference")
            accepted[h["owner"]] = plans.pop()
    if set(accepted) != {e["owner"] for e in report["enrollment"] if e["admitted"]}:
        raise ValueError("Unmatched admissions")
    rows = {(r["owner"], r["changed"], r["width"], r["arm"]): r["outcome"] for r in report["rows"]}
    if len(rows) != len(report["rows"]) or len(rows) != len(accepted)*16:
        raise ValueError("Missing pair")
    slopes = {}
    for changed, label in ((False, "stable"), (True, "repriced")):
        by_owner = {n: [] for n in accepted}
        for w in (4, 20, 36, 52):
            cell, = [c for c in counts["cells"] if c["changed"] == changed and c["width"] == w]
            charged, old_cost = [], 0
            for n, ref in accepted.items():
                a, b = (rows[n, changed, w, arm] for arm in ("procedure", "facts"))
                gap = int(a["plan"] == ref) - int(b["plan"] == ref)
                by_owner[n].append(gap)
                if a["delivered"] and b["delivered"]:
                    charged.append(sum(a["charges"].values())-sum(b["charges"].values()))
                    old_cost += 12*gap*int(changed)
            if ((len(charged), sum(charged), old_cost, sum(charged)-old_cost)
                    != (cell["paired"]["n"], cell["paired"]["total"], cell["old_cost"], cell["residual_cost"])):
                raise ValueError("Direct accounting mismatch")
        vectors = list(by_owner.values())
        slopes[label] = verify_panel(counts[label], vectors, counts["missing"][label])
        verify_panel(counts["untouched"][label], [x for n, x in by_owner.items() if n > 6], None)
        if counts["missing"][label] != bounds(slopes[label]):
            raise ValueError("Incorrect censoring interval")
    return {"histories": len(accepted), "reconstructed_pairs": len(rows)//2,
            "price_conditions": 2, "distinct_missing_slopes": 17, "registered_test": None}
