"""Post hoc branch alignment in two frozen twelve-box experiments.

Given an executed correction, invert the transition to find the only physical
transfer that would deliver with it. Different IDs with the same transfer are
one branch. The public CLI checks margins only. Counting matches requires the
verified paired trajectories. The controls below are reference distributions
over box sets, not probabilities for an agent.
"""

from collections import Counter
from fractions import Fraction
from itertools import combinations
import json
from pathlib import Path


ARMS = ("procedure", "facts")
REFS = ("error_counts", "directions", "directions_and_overlap")
BINS = frozenset("ABCDEFGHIJKL")
KEYS = ("wrong alternate alternate_best same_cost_alternate wrong_on_best missed extra "
        "exact_previous previous_goal exact_closer rule_closer similar_size "
        "same_delivered both_best_delivered invalid").split()


def check(value):
    if not value:
        raise ValueError("Incompatible branch totals")


def transfer(initial, target, moved):
    return frozenset(initial) ^ frozenset(target) ^ frozenset(moved)


def wrong_set(routes, selected, initial, target, old_set, old_rule, fix):
    """Summarize one valid but rejected correction without identifiers."""
    states = {frozenset(v) for v in routes.values()}
    move = frozenset(routes[selected])
    current = frozenset(initial) ^ move
    need = current ^ frozenset(target)
    proposed = frozenset(fix)
    check(len(proposed) == len(fix) and proposed <= BINS and proposed != need)
    inverse = transfer(initial, target, proposed)
    check(move != inverse and need == transfer(initial, target, move))
    best = min(len(transfer(initial, target, s)) for s in states)
    hits = inverse in states
    ref = [0]*len(REFS)
    denom = [0]*len(REFS)
    # Keep both the number of omitted and of extra boxes fixed. Then also
    # match direction counts, then overlap with the former correction.
    for candidate in combinations(sorted(BINS), len(proposed)):
        trial = frozenset(candidate)
        if len(trial & need) != len(proposed & need):
            continue
        allowed = transfer(initial, target, trial) in states
        for idx, box_set in enumerate((None, current, old_set)):
            if box_set is not None and len(trial & box_set) != len(proposed & box_set):
                break
            denom[idx] += 1
            ref[idx] += int(allowed)
    dist = len(proposed ^ need)
    tallies = dict(wrong=1, alternate=int(hits), alternate_best=int(hits and len(fix) == best),
                   same_cost_alternate=int(hits and len(fix) == len(need)),
                   wrong_on_best=int(len(need) == best), similar_size=int(len(need) == len(fix)),
                   missed=len(need-proposed), extra=len(proposed-need),
                   exact_previous=int(proposed == old_set), previous_goal=int(proposed == old_rule),
                   exact_closer=int(len(proposed ^ old_set) < dist),
                   rule_closer=int(len(proposed ^ old_rule) < dist))
    return tallies, {k: Fraction(ref[i], denom[i]) for i, k in enumerate(REFS)}


def views(v):
    if v == 57:
        return [(20, None)]
    check(v == 58)
    return [(47, 1), (47, 8), (1, 0)]


def derive(plan, report, v):
    output = []
    for entries, layout in views(v):
        for changed in (False, True):
            groups = {}
            for r in report["rows"]:
                if r["entries"] == entries and r["changed"] == changed and layout in (None, r["better"]):
                    pair = groups.setdefault(r["scene"], {})
                    check(r["arm"] not in pair)
                    pair[r["arm"]] = r
            check(len(groups) >= 2)
            sums = {arm: Counter(dict.fromkeys(KEYS, 0)) for arm in ARMS}
            pooled = Counter(dict.fromkeys(REFS, Fraction()))
            same = joint_best = same_id = 0
            for pair in groups.values():
                check(set(pair) == set(ARMS))
                x, y = (pair[a] for a in ARMS)
                check(all(x[k] == y[k] for k in ("routes", "owner", "initial", "target")))
                g = plan["schedule"][x["owner"]-1]
                practice = g["practice"][0]
                old_delta = frozenset(practice["initial"]) ^ frozenset(practice["target"])
                old_set = old_delta ^ frozenset(g["old"])
                labels = [r["outcome"]["relay"] for r in (x, y)]
                moves = [x["routes"][k] for k in labels]
                need = {m: transfer(x["initial"], x["target"], m) for m in set(x["routes"].values())}
                best = min(map(len, need.values()))
                match = moves[0] == moves[1]
                both_best = all(len(need[m]) == best for m in moves)
                same += int(match)
                same_id += int(labels[0] == labels[1])
                joint_best += int(both_best)
                for arm, label, move in zip(ARMS, labels, moves, strict=True):
                    o = pair[arm]["outcome"]
                    check(o["delivered"] == (o["repair"] is not None and set(o["repair"]) == need[move]))
                    if o["delivered"]:
                        sums[arm]["same_delivered"] += int(match)
                        sums[arm]["both_best_delivered"] += int(both_best)
                    elif o["repair"] is None:
                        sums[arm]["invalid"] += 1
                    else:
                        counts, ref = wrong_set(x["routes"], label, x["initial"], x["target"], old_set,
                                                old_delta ^ frozenset(move), o["repair"])
                        sums[arm].update(counts)
                        pooled.update(ref)
            output.append(dict(entries=entries, layout=layout, changed=changed, pairs=len(groups),
                               same_state=same, same_label=same_id, both_best=joint_best,
                               reference_sums={k: str(q) for k, q in pooled.items()}, **sums))
    return output


def count(x):
    return type(x) is int and x >= 0


def verify(data, stats, v):
    """Check the denominators, feasible intersections, work and error counts."""
    expected = [(e, k, c) for e, k in views(v) for c in (False, True)]
    for line, (e, k, c) in zip(data, expected, strict=True):
        check(set(line) == set(("entries layout changed pairs same_state same_label both_best "
                               "reference_sums procedure facts").split()))
        check((line["entries"], line["layout"], line["changed"]) == (e, k, c))
        cells = [r for r in stats["cells"] if r["entries"] == e and r["changed"] == c and k in (None, r["layout"])]
        n = sum(r["n"] for r in cells)
        check(n == line["pairs"] and n >= 2)
        check(all(count(line[j]) for j in ("pairs", "same_state", "same_label", "both_best")))
        check(line["same_label"] <= line["same_state"] <= n)
        check(set(line["reference_sums"]) == set(REFS))
        check(all(0 <= Fraction(s) <= sum(line[a]["wrong"] for a in ARMS)
                  for s in line["reference_sums"].values()))
        both = line["both_best"]
        totals = {a: sum((Counter(r[a]) for r in cells), Counter()) for a in ARMS}
        check(max(0, sum(t["best_route"] for t in totals.values())-n) <= both)
        for a in ARMS:
            t, f = totals[a], line[a]
            check(set(f) == set(KEYS) and all(map(count, f.values())))
            check(n == t["valid"] and f["invalid"] == t["missing_fix"]+t["invalid_fix"])
            check(f["wrong"] == t["wrong_fix"])
            missing_best = t["best_route"]-t["optimal"]-f["wrong_on_best"]
            check(0 <= missing_best <= f["invalid"])
            check(f["alternate_best"] <= f["alternate"] <= f["wrong"])
            check(f["same_cost_alternate"] <= min(f["similar_size"], f["alternate"]))
            check(f["exact_previous"] <= f["exact_closer"] <= f["wrong"])
            check(f["previous_goal"] <= f["rule_closer"] <= f["wrong"])
            check(f["missed"]+f["extra"] >= f["wrong"] and both <= t["best_route"])
            check(f["both_best_delivered"] <= min(t["optimal"], both))
            check(t["optimal"]-f["both_best_delivered"] <= t["best_route"]-both)
            check(f["same_delivered"] <= min(t["delivered"], line["same_state"]))
            check(t["delivered"]-f["same_delivered"] <= n-line["same_state"])
            base = 6 if (v == 58 and (not c or e == 1)) else 4
            missing_work = n*base+t["regret"]+f["extra"]-f["missed"]-t["work"]-t["failed_work"]
            check((base-2)*f["invalid"] <= missing_work <= 12*f["invalid"])
            if missing_best == f["invalid"]:
                check(missing_work == (base-2)*missing_best)
            if not c:
                check(f["rule_closer"] == f["previous_goal"] == 0)
            if e == 1:
                check(line["same_state"] == both == n and f["alternate"] == 0)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    records = json.loads((here/"branch-alignment.json").read_bytes())
    check(set(records) == {"57", "58"})
    for v, root in ((57, here.parent/"release-v57-relay-methods"), (58, here)):
        verify(records[str(v)], json.loads((root/"aggregates.json").read_bytes()), v)
    print("Branch consistency checks passed. Exact identities require the private traces.")
