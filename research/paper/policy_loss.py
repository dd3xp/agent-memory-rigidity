"""Post-study choice of a fixed memory method on the released v64 cells.

The six cells each contain the same number of orders. In a mixture, loss and
regret are expressed per 32 orders. A missed delivery adds a nonnegative penalty
to the observed operation charge. No trace or model access.
"""
from fractions import Fraction
from itertools import combinations, pairwise
import json

from research.paper.delivery_tradeoff import ARMS, RESULTS, WIDTHS, Loss, main_panels


def released_cells(data):
    panels = main_panels(data)  # validates support, dimensions and both sides of every bill
    assigned = data["models"]["gemini-3.5-flash-lite"]["scientific"]["assigned"]
    cells = {}
    for price in panels:
        for width in WIDTHS:
            key = f"{width}-{price}"
            values = assigned["cells"][key]
            cells[key] = {
                a: Loss(v["price"], values["n"] - v["delivered"])
                for a, v in values["totals"].items()
            }
    return cells, panels


def regret_lines(cells, method):
    """Against the best fixed method, worst mixtures reduce to single cells.

    max_weights max_b sum_i w_i (loss_i(method) - loss_i(b))
    = max_b max_i (loss_i(method) - loss_i(b)).
    """
    return {row[method] - other for row in cells.values() for other in row.values()}


def intersections(lines):
    points = {Fraction(0)}
    for first, second in combinations(lines, 2):
        d = first - second
        if d.unfilled:
            x = Fraction(-d.bill, d.unfilled)
            if x > 0:
                points.add(x)
    return sorted(points)


def envelope(lines):
    """Keep just the affine pieces attaining the maximum on an open interval."""
    knots = intersections(lines)
    parts = []
    for lo, hi in pairwise(knots + [knots[-1] + 2]):
        winner = max(lines, key=lambda f: f.at((lo + hi) / 2))
        if not parts or parts[-1] != winner:
            parts.append(winner)
    return parts


def winners(families, x):
    losses = {a: max(f.at(x) for f in family) for a, family in families.items()}
    return sorted(a for a in losses if losses[a] == min(losses.values()))


def regions(families):
    knots = intersections(set().union(*families.values()))
    out = []
    for lo, hi in pairwise(knots + [knots[-1] + 2]):
        at = winners(families, lo)
        right = winners(families, (lo + hi) / 2)
        if not out or at != out[-1]["until_next"] or at != right:
            out.append(dict(penalty=str(lo), at=at, until_next=right))
    return out


def certificate(cells, penalty):
    """Optimal randomization certificate for 10 <= penalty <= 58.

    The two eight-solution cells suffice for a lower bound. Weighting their cell regrets
    equalizes facts and rule. A method mixture attains that same upper bound.
    """
    if not 10 <= penalty <= 58:
        raise ValueError("Certificate covers only the stated penalty interval")
    q = Fraction(4, 20 + penalty)
    costs = {k: {a: loss.at(penalty) for a, loss in row.items()} for k, row in cells.items()}
    regret = {k: {a: c - min(row.values()) for a, c in row.items()} for k, row in costs.items()}
    upper = max((1 - q) * v["facts"] + q * v["awm_rule"] for v in regret.values())
    # This lower bound uses a different best comparator per cell. The adversary
    # may choose either pure cell, so the maximum cannot be below their average.
    lower = min(q * regret["8-stable"][a] + (1 - q) * regret["8-changed"][a] for a in ARMS)
    if upper != lower:
        raise ValueError("Policy and lower bound disagree")
    return dict(rule_probability=str(q), worst_gap=str(upper))


def calculate():
    data = json.loads((RESULTS / "release-v64-awm-main" / "main-aggregates.json").read_bytes())
    cells, panels = released_cells(data)
    pieces = {a: envelope(regret_lines(cells, a)) for a in ARMS}
    return dict(
        source="v64", model="gemini-3.5-flash-lite",
        cell_orders=32, panel_orders=96, fees_include_unsuccessful=True,
        cells={k: {a: vars(v) for a, v in row.items()} for k, row in cells.items()},
        balanced_widths={k: regions({a: [v] for a, v in row.items()}) for k, row in panels.items()},
        worst_regret_max_of={a: list(map(vars, p)) for a, p in pieces.items()},
        least_worst_regret=regions(pieces),
        mixed_examples={str(p): certificate(cells, p) for p in (10, 20, 58)},
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
