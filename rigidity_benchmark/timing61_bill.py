"""Standalone tariff check. Only the posted tariffs and the release format are used."""

from collections import Counter
from functools import cache
from itertools import product

RATES = ((34, 50, 38, 40, 42, 44, 46, 48), (34, 22, 38, 40, 42, 44, 46, 48))
D = (4, 10)
ARMS = ("facts", "procedure")
STARTS = ("free", "assigned")
LOOK = ("inspect", "inspect")
SKIP = ("waive", "waive")
OLD = ("stage:0", "stage:0")


def require(ok):
    if not ok:
        raise ValueError("Inconsistent paired tariffs, path or published margin")


def moves(kind, separate):
    labels = [kind+":"+str(i) for i in range(8)]
    if separate:
        return product(labels, repeat=2)
    return ((a, a) for a in labels)


def routes():
    for stage in moves("stage", True):
        for deliver in moves("finish", True):
            yield LOOK, stage, deliver
    for stage in moves("stage", False):
        for deliver in moves("finish", True):
            yield stage, LOOK, deliver
        for deliver in moves("finish", False):
            yield stage, SKIP, deliver


def terms(path):
    """Return the two list prices including inspection and the two switch indicators."""
    staged = path[int(path[0] == LOOK)]
    final = path[2]
    prices = tuple(RATES[i][int(v[-1])] + 2*(LOOK in path) for i, v in enumerate(final))
    switches = tuple(int(x[-1] != y[-1]) for x, y in zip(staged, final, strict=True))
    return prices, switches


@cache
def floors(d):
    require(d in D)
    best = {}
    for path in routes():
        prices, switches = terms(path)
        total = sum(prices) + d*sum(switches)
        for length in range(4):
            key = path[:length]
            best[key] = min(best.get(key, total), total)
    require(best[()] == 60 and best[(OLD,)] == (64 if d == 4 else 68))
    return best


def audit(o, start, d):
    path = tuple(tuple(t) for t in o["steps"])
    offset = int(start == "assigned")
    best = floors(d)
    require(start in STARTS and path in best and path[:offset] == (OLD,)*offset)
    require(o["delivered"] is (len(path) == 3))
    if len(path) < 3:
        spent = 2*(LOOK in path) + 14*any(m[0].startswith("stage:") for m in path)
        require(o["paid"] == [spent, spent] and o["gaps"] is None)
        return None
    prices, switches = terms(path)
    expected = [p + d*s for p, s in zip(prices, switches, strict=True)]
    minimum = [best[path[:i]] for i in range(4)]
    gaps = [minimum[i+1]-minimum[i] if i >= offset else 0 for i in range(3)]
    require(expected == o["paid"] and sum(expected) == minimum[3] and gaps == o["gaps"])
    return dict(base=sum(prices), switches=sum(switches))


def label(o, start):
    step = int(start == "assigned")
    if len(o["steps"]) == step:
        return "missing"
    move = tuple(o["steps"][step])
    if move == LOOK:
        return "inspect"
    if step:
        require(move == SKIP)
        return "waive"
    return "stage_old" if move == OLD else "stage_other"


def labels_for(start):
    return (["inspect", "waive", "missing"] if start == "assigned" else
            ["inspect", "stage_old", "stage_other", "missing"])


def check_margins(table, start, cell):
    labels = labels_for(start)
    require(len(table) == len(labels) and all(len(row) == len(labels) for row in table))
    for arm, counts in zip(ARMS, (map(sum, table), map(sum, zip(*table, strict=True))), strict=True):
        a = cell[arm]
        expected = ([a["inspect_second"], a["waive"]] if start == "assigned" else
                    [a["inspect_first"], a["pay_old_first"], a["pay_other_first"]])
        require(list(counts) == expected+[sum(map(sum, table))-a["entered"]])
        require(sum(expected) == a["entered"])


def matrix(groups, start, d, cell):
    """Rows use facts, columns use procedure. Never infer the timing from the bill."""
    labels = labels_for(start)
    counts = Counter(tuple(label(pair[a], start) for a in ARMS) for pair in groups)
    table = [[counts[i, j] for j in labels] for i in labels]
    m = cell["pairs"]
    require(m["forward"] == table[0][1] and m["reverse"] == table[1][0])
    require(m["net"] == m["forward"]-m["reverse"])
    require(m["observed"] == sum(sum(row[:-1]) for row in table[:-1]))
    require(m["missing"] + m["observed"] == len(groups) == sum(counts.values()))
    require(m["other_observed"] + m["forward"] + m["reverse"] == m["observed"])
    costs, delivered = [], []
    for arm in ARMS:
        outcomes = [p[arm] for p in groups]
        done = [o for o in outcomes if o["delivered"]]
        a = cell[arm]
        require(a["delivered"] == len(done))
        require(a["entered"] == sum(label(o, start) != "missing" for o in outcomes))
        require(a["completed_cost"] == sum(sum(o["paid"]) for o in done))
        require(a["incomplete_cost"] == sum(sum(o["paid"]) for o in outcomes if not o["delivered"]))
        require(a["forced_paid"] == len(outcomes)*28*int(start == "assigned"))
        require(a["optimum"] == sum(sum(o["paid"]) == floors(d)[(OLD,) if start == "assigned" else ()]
                                     for o in done))
        for i, k in enumerate(("first_gap", "second_gap", "final_gap")):
            require(a[k] == sum(o["gaps"][i] for o in done))
        costs.append([sum(o["paid"]) for o in outcomes])
        delivered.append([o["delivered"] for o in outcomes])
    both = [i for i, (f, p) in enumerate(zip(*delivered, strict=True)) if f and p]
    require(m["joint"] == len(both))
    require(m["joint_gap"] == sum(costs[1][i]-costs[0][i] for i in both))
    require(m["joint_gap"] == sum(m[k] for k in ("first_gap", "second_gap", "final_gap")))
    return dict(labels=labels, counts=table)


def decomposition(sums):
    """Rows are the observed regime, columns the valuation. All numbers are signed totals."""
    base, switches = [], []
    for t in D:
        f, p = (sums[str(t)][a] for a in ARMS)
        base.append(p["base"]-f["base"])
        switches.append(p["switches"]-f["switches"])
    h = [[b+d*s for d in D] for b, s in zip(base, switches, strict=True)]
    tariff = [row[1]-row[0] for row in h]
    actions = [h[1][i]-h[0][i] for i in (0, 1)]
    raw = h[1][1]-h[0][0]
    price = 3*sum(switches)
    path = base[1]-base[0] + 7*(switches[1]-switches[0])
    require(raw == tariff[0]+actions[1] == tariff[1]+actions[0] == price+path)
    require(2*price == sum(tariff) and 2*path == sum(actions))
    return dict(bills=h, raw_change=raw, price_at_fixed_actions=tariff, actions_at_fixed_price=actions,
                average_price_component=price, average_action_component=path)


def writer_groups(plan, report):
    """Re-bind paired decisions by the scheduled cell and the private randomized order."""
    require(report["study"] == plan["study"] == "release-v61-inspection-timing")
    bits = report["allocation"]
    require(len(bits) == 32 and all(type(b) is int and b in (0, 1) for b in bits))
    rows = iter(report["rows"])
    require(len(plan["schedule"]) == 8)
    for group, flags in zip(plan["schedule"], report["enrollment"], strict=True):
        if not flags["admitted"]:
            continue
        outcomes = {(s, t): {} for s in STARTS for t in D}
        for job in group["sequence"]:
            row = next(rows, None)
            require(row is not None and row["owner"] == group["owner"])
            require(all(row[k] == v for k, v in job.items()))
            arm = ARMS[bits[job["scene"]-1] ^ job["position"]]
            cell = outcomes[job["start"], job["lost"]]
            require(row["arm"] == arm and arm not in cell)
            cell[arm] = row["outcome"]
        require(all(set(a) == set(ARMS) for a in outcomes.values()))
        yield outcomes
    require(next(rows, None) is None)


def block(panels, start, cells):
    """Only complete four-trajectory blocks contribute to the cross-price contrast."""
    usable = []
    for panel in panels:
        checks = {(t, a): audit(panel[start, t][a], start, t) for t in D for a in ARMS}
        if all(checks.values()):
            usable.append(checks)
    out = dict(complete=len(usable), incomplete=len(panels)-len(usable))
    out["choices"] = {str(t): matrix([p[start, t] for p in panels], start, t, cells[f"{start}-{t}"])
                      for t in D}
    if len(usable) < 2:
        return out
    sums = {str(t): {a: {k: sum(w[t, a][k] for w in usable) for k in ("base", "switches")}
                     for a in ARMS} for t in D}
    out.update(totals=sums, **decomposition(sums))
    if not out["incomplete"]:
        for i, t in enumerate(D):
            require(out["bills"][i][i] == cells[f"{start}-{t}"]["pairs"]["joint_gap"])
    return out


def verify_table(result, primary):
    """Public check, using only the two aggregate tables."""
    require(result["histories"] == primary["retained"] >= 2)
    require(result["prices"] == list(D))
    for start in STARTS:
        row = result[start]
        require(row["complete"]+row["incomplete"] == result["histories"])
        require(min(row["complete"], row["incomplete"]) >= 0)
        for i, t in enumerate(D):
            m = primary["cells"][f"{start}-{t}"]["pairs"]
            table = row["choices"][str(t)]["counts"]
            require(row["choices"][str(t)]["labels"] == labels_for(start))
            check_margins(table, start, primary["cells"][f"{start}-{t}"])
            require(all(type(x) is int and x >= 0 for line in table for x in line))
            require(sum(map(sum, table)) == result["histories"])
            require(table[0][1] == m["forward"] and table[1][0] == m["reverse"])
            require(m["observed"] == sum(sum(line[:-1]) for line in table[:-1]))
            require(row["complete"] <= m["joint"])
            if not row["incomplete"]:
                require(row["complete"] == m["joint"])
                require(row["bills"][i][i] == m["joint_gap"])
            if row["complete"] < 2:
                require(set(row) == {"complete", "incomplete", "choices"})
                continue
            for arm in ARMS:
                totals = row["totals"][str(t)][arm]
                require(0 <= totals["switches"] <= 2*row["complete"])
                require(56*row["complete"] <= totals["base"] <= 102*row["complete"])
                if not row["incomplete"]:
                    margin = primary["cells"][f"{start}-{t}"][arm]
                    require(totals["base"] + t*totals["switches"] == margin["completed_cost"])
        if row["complete"] < 2:
            continue
        for k, expected in decomposition(row["totals"]).items():
            require(row[k] == expected)
    return True


def aggregate(plan, report, primary):
    panels = list(writer_groups(plan, report))
    require(len(panels) == primary["retained"])
    if len(panels) < 2:
        for p in panels:
            for (s, t), pair in p.items():
                for outcome in pair.values():
                    audit(outcome, s, t)
        return None
    out = dict(histories=len(panels), prices=list(D))
    for start in STARTS:
        out[start] = block(panels, start, primary["cells"])
    verify_table(out, primary)
    return out
