"""Recalculate support for the two openness contrasts from public tables only.

A task offers N possible methods, K of them cheaper than the old method.
Use only changed goals. Keep repetitions nested and releases separate.
"""

from fractions import Fraction
import json
from pathlib import Path


RESULTS = Path(__file__).resolve().parents[2]
ARMS = ("procedure", "facts")


def check(test):
    if not test:
        raise ValueError("Unmatched opening design or grouped count")


def table(data, fields, keep, coordinates):
    rows = {}
    for r in data["cells"]:
        if r["changed"] and keep(r):
            key = tuple(r[f] for f in fields)
            check(key in coordinates and key not in rows and r["n"] == data["admissions"])
            rows[key] = tuple(r[a]["old"] for a in ARMS)
            check(all(type(v) is int and 0 <= v <= r["n"] for v in rows[key]))
    check(set(rows) == set(coordinates))
    return rows


def pricing(data):
    # At width 10 both menus still offer just one lower price.
    # Keep that equal-count comparison visible and out of the K contrast.
    grid = [(width, split) for width in (10, 60, 110, 160) for split in (False, True)]
    old = table(data, ("width", "split"), lambda r: r["width"] > 1, grid)
    n = data["admissions"]
    same = [list(old[10, split]) for split in (False, True)]
    one, many = [[sum(old[w, split][i] for w in (60, 110, 160)) for i in (0, 1)] for split in (False, True)]
    return dict(equal_counts=same, per_equal_menu=n, one_cheaper=one, more_cheaper=many,
                per_panel=3*n, old_change=[b-a for a, b in zip(one, many, strict=True)],
                change_of_gap=str(Fraction(many[0]-many[1]-one[0]+one[1], 3*n)))


def relay(data, width, totals, cheaper):
    grid = [(m, k) for m in totals for k in cheaper]
    old = table(data, ("methods", "cheaper"), lambda r: r["entries"] == width, grid)
    n = data["admissions"]
    points = {(m, k): p-f for (m, k), (p, f) in old.items()}
    evidence = [(1 if m == totals[1] else -1, 1 if k == cheaper[1] else -1, v)
                for (m, k), v in points.items() if v]
    # Rank of observed nonzero contrast contributions, not design matrix rank.
    rank = len({x*y for x, y, _ in evidence})
    effects = [sum(t[i]*t[2] for t in evidence) for i in (0, 1)]
    return dict(opportunities_per_arm=4*n, per_axis_level=2*n, width=width,
                returns=[dict(methods=m, cheaper=k, procedure=p, facts=f) for (m, k), (p, f) in sorted(old.items())],
                total_returns=sum(map(sum, old.values())), contributing_cells=len(evidence),
                contribution_rank=rank, net_methods=str(Fraction(effects[0], 2*n)),
                net_cheaper=str(Fraction(effects[1], 2*n)))


def results():
    def read(name):
        return json.loads((RESULTS/name/"aggregates.json").read_bytes())

    return dict(v54=pricing(read("release-v54-better-choices")),
                v57=relay(read("release-v57-relay-methods"), 20, (8, 16), (3, 5)),
                v58=relay(read("release-v58-relay-balanced"), 47, (16, 40), (1, 8)))


if __name__ == "__main__":
    print(json.dumps(results(), sort_keys=True, indent=2))
