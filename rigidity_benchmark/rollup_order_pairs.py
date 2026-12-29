"""v69. Score optimal delivery on all matched workflows, keeping refused orders."""

from collections import Counter
from itertools import combinations, product

from .openness47_design import task
from .rollup43_score import exact
from .rollup_order_design import CONTROLS, HISTORIES, POSITIONS, PRICES, eligibility, validate
from .rollup_scope_pairs import _decision, _marginal, _pair
from .schedule_offers import require


MOVES = tuple(combinations(POSITIONS, 2))


def _read(group, panel):
    arms = ("procedure", group["control"])
    require(set(panel) == set(product(PRICES, arms, POSITIONS)))
    rows = {}
    for price, changed in PRICES.items():
        job = task(group, item=dict(width=2, changed=changed))
        for arm, pos in product(arms, POSITIONS):
            key = (price, arm, pos)
            require(panel[key] is not None)  # Uncertain transmission blocks inference.
            rows[key] = _decision(group, job, changed, panel[key])
    return rows


def _best(decision, price):
    return int(decision.state == ("other" if PRICES[price] else "old"))


def _deltas(rows, start, end):
    return [_best(r[end], end[0]) - _best(r[start], start[0]) for r in rows]


def _move(rows, start, end):
    price = start[0]
    require(price == end[0])
    stats = _pair(rows, start, end, PRICES[price])
    gains = _deltas(rows, start, end)
    # Saving = base + L * more_delivered, with L an extra loss per unfilled job.
    saves = sum(r[start].cost - r[end].cost for r in rows)
    delivered = sum(int(r[end].old is not None) - int(r[start].old is not None) for r in rows)
    return dict(**stats, better=gains.count(1), worse=gains.count(-1), same=gains.count(0),
                base_saved=saves if rows else None, more_delivered=delivered if rows else None)


def _by_arm(rows, arm):
    totals = {}
    for price in PRICES:
        cells = {}
        for position in POSITIONS:
            items = [r[price, arm, position] for r in rows]
            cells[position] = dict(**_marginal(items), optimal=sum(_best(v, price) for v in items))
        moves = {a+"-"+b: _move(rows, (price, arm, a), (price, arm, b)) for a, b in MOVES}
        totals[price] = dict(cells=cells, moves=moves)
    cross = {}
    for a, b in MOVES:
        votes = [_deltas(rows, (price, arm, a), (price, arm, b)) for price in PRICES]
        counts = Counter(zip(*votes, strict=True))
        cross[a+"-"+b] = {str(s): {str(c): counts[s, c] for c in (-1, 0, 1)} for s in (-1, 0, 1)}
    return dict(prices=totals, stable_by_changed=cross)


def _stratum(rows, control):
    matched = {}
    for price in PRICES:
        matched[price] = {p: _move(rows, (price, control, p), (price, "procedure", p))
                          for p in POSITIONS}
    return dict(eligible=len(rows), procedure=_by_arm(rows, "procedure"),
                comparator=_by_arm(rows, control), control_to_self=matched)


def _primary(rows):
    start, end = [("changed", "procedure", k) for k in ("early", "near")]
    votes = _deltas(rows, start, end)
    missing = HISTORIES - len(rows)
    diff = sum(votes)
    test = exact(votes) if any(votes) else None
    direction = "undetermined"
    if test and test["two_sided_p"] <= 0.05:
        direction = "improved" if diff > 0 else "worsened"
    move = _move(rows, start, end)
    return dict(eligible=len(votes), net=diff, rate=diff/len(votes) if votes else None,
                planned_net_bounds=[diff-missing, diff+missing], test=test, direction=direction,
                delivery_drop=(move["more_delivered"] < 0) if votes else None,
                fewer_costly_on_common=(move["left_extra_cost"] > 0) if move["joint"] else None)


def evaluate(plan, seed, histories, panels, *, synthetic):
    """Require a panel (possibly empty) for every allocated history."""
    validate(plan, seed, synthetic=synthetic)
    require(all(type(k) is int for k in panels) and set(panels) == set(range(1, HISTORIES + 1)))
    strata = {c: [] for c in CONTROLS}
    missing = Counter()
    for g, h in zip(plan["groups"], histories, strict=True):
        panel = panels[g["owner"]]
        status = eligibility(g, h)
        if not status["eligible"]:
            require(panel == {})
            missing["no_success"] += int(not status["successes"])
            missing["no_workflow"] += int(not status["written"])
            continue
        strata[g["control"]].append(_read(g, panel))
    rows = [r for group in strata.values() for r in group]
    return dict(planned=HISTORIES, eligible=len(rows), acquisition=3*HISTORIES,
                observed=12*len(rows), withheld=12*(HISTORIES-len(rows)),
                no_success=missing["no_success"], no_workflow=missing["no_workflow"],
                primary=_primary(rows), procedure=_by_arm(rows, "procedure"),
                by_control={c: _stratum(group, c) for c, group in strata.items()})
