"""Decompose matched old-choice differences without selecting on successful delivery.

Applies to the numerical v52 tasks. The six orders are arithmetic decompositions,
not interventions on an agent. No world, decoder or request is re-executed.
"""
from collections import Counter
from itertools import permutations, product

from . import pick52_design as d
from . import pick52_rescore as rescore
from . import pick52_score as score


FACTORS = ("procedure_choice", "facts_choice", "eligibility")
ORDERS = tuple(permutations(FACTORS))
EVENTS = ("procedure_vs_other", "facts_vs_other", "procedure_vs_miss", "facts_vs_miss")


def events(table, p, f):
    """Only a verified old solution may count as reuse. Both missing gives all zeros."""
    old_p = table.get(p, {}).get("old", 0)
    old_f = table.get(f, {}).get("old", 0)
    return dict(procedure_vs_other=old_p*int(f in table and not old_f),
                facts_vs_other=old_f*int(p in table and not old_p),
                procedure_vs_miss=old_p*int(f not in table),
                facts_vs_miss=old_f*int(p not in table))


def net(row):
    return row["procedure_vs_other"] - row["facts_vs_other"] + row["procedure_vs_miss"] - row["facts_vs_miss"]


def order_totals(samples):
    """Each sample is (two submitted pairs, two scoring tables), in common label space."""
    samples = list(samples)
    corners = {}
    for factors in product((0, 1), repeat=3):
        i, j, k = factors
        corner = Counter(dict.fromkeys(EVENTS, 0))
        for pairs, tables in samples:
            p, f = pairs[i][0], pairs[j][1]
            result = events(tables[k], p, f)
            if net(result) != tables[0].get(p, {}).get("old", 0) - tables[0].get(f, {}).get("old", 0):
                raise ValueError("Old solution or endpoint changed")
            corner.update(result)
        corners[factors] = corner
    start = corners[0, 0, 0]
    end = corners[1, 1, 1]
    marginals = {e: {name: [] for name in FACTORS} for e in EVENTS}
    for order in ORDERS:
        state = dict.fromkeys(FACTORS, 0)
        prev = start
        for name in order:
            state[name] = 1
            next_corner = corners[tuple(state[k] for k in FACTORS)]
            move = {e: next_corner[e] - prev[e] for e in EVENTS}
            if name == "eligibility" and (net(move) or move["procedure_vs_other"] < 0
                    or move["facts_vs_other"] < 0 or move["procedure_vs_miss"] > 0 or move["facts_vs_miss"] > 0):
                raise ValueError("Invalid nested feasibility comparison")
            for e in EVENTS:
                marginals[e][name].append(move[e])
            prev = next_corner

    result = {}
    for e, axes in marginals.items():
        delta = end[e]-start[e]
        if any(sum(axes[k][i] for k in FACTORS) != delta for i in range(len(ORDERS))):
            raise ValueError("Incorrect allocation")
        result[e] = dict(start=start[e], end=end[e], change=delta,
                         terms={k: dict(min=min(a), max=max(a), sum_six=sum(a)) for k, a in axes.items()})
    return dict(n=len(samples), old_gap_start=net(start), old_gap_end=net(end), events=result)


def label(action):
    choice = action["choices"]
    return tuple(choice[k] for k in d.GROUPS) if choice else None


def paired(plan, report):
    """Return grouped diagnostics, keeping both histories and all actions private."""
    panels = score.panels(plan, report)
    if not panels:
        return []
    points = {(r["owner"], r["width"], r["changed"], r["many"], r["arm"]): label(r["outcome"])
              for r in report["rows"]}
    groups = [g for g, e in zip(plan["schedule"], report["enrollment"], strict=True) if e["admitted"]]
    output = []
    for axis, a, b in rescore.contrasts():
        if axis != "width":
            continue
        cases = []
        for g, panel in zip(groups, panels, strict=True):
            pairs = [tuple(points[(g["owner"],) + x + (arm,)] for arm in score.ARMS) for x in (a, b)]
            tables = [rescore.kernel(g, x) for x in (a, b)]
            rescore.check(axis, *tables)
            for x, pair, table in zip((a, b), pairs, tables, strict=True):
                row = events(table, *pair)
                for i, arm in enumerate(score.ARMS):
                    observed = panel[x][arm]
                    other = panel[x][score.ARMS[1-i]]
                    if row[arm+"_vs_miss"] != observed["old"]*(1-other["delivered"]):
                        raise ValueError("Wrong delivery margin")
                    if row[arm+"_vs_other"]:
                        amount = observed["delivered_work"]-other["delivered_work"]
                        if not other["delivered"] or not amount or (amount > 0) != x[1]:
                            raise ValueError("Old option not a strict price extreme")
            cases.append((pairs, tables))
        output.append(dict(changed=a[1], many=a[2], low=a[0], high=b[0], **order_totals(cases)))
    return output


def fixed_copy(plan):
    """Exact repriced alternatives for a 1/4 copy rule against independent uniform row minima."""
    d.allowed_slots(plan)
    rows = []
    for many in (False, True):
        for width in score.OPEN:
            results = set()
            for g in plan["schedule"]:
                x = dict(width=width, changed=True, many=many)
                spec = d.job(g, x)
                choices = []
                for group in d.GROUPS:
                    opts = spec["options"][group]
                    lowest = min(r[2] for r in opts)
                    choices.append([r for r in opts if r[2] == lowest])
                triples = list(product(*choices))
                hits = [r for r in triples if abs(sum(o[1] for o in r)) <= spec["max_abs_error"]]
                origin = d.encode(g, d.OLD)
                if (len(triples) != 125 or any(sum(o[2] for o in t) != 12 for t in triples)
                        or any(origin[k] in [o[0] for o in opts] for k, opts in zip(d.GROUPS, choices, strict=True))):
                    raise ValueError("Invalid minimum-price policy")
                results.add(len(hits))
            if len(results) != 1:
                raise ValueError("Minimum-price support differs across histories")
            count = results.pop()
            rows.append(dict(width=width, many=many, denominator=500, old_gap=125,
                             old_vs_cheaper=count, old_vs_miss=125-count))
    return rows
