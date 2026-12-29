"""One-way v69 publication from verified, settled results to a fixed count schema."""
from collections import Counter, defaultdict
import json
import re

from .rollup_order_review import (CHANGES, MASKS, OUTCOMES, PLACES, PRICES, ROLES,
                                  STRATA, TRIPLES, keys, require, review)


def _outcome(result):
    keys(result, ("delivered", "plan", "operations", "cost", "charges", "totals", "status"))
    cost = result["cost"]
    charges = result["charges"]
    require(type(cost) is int and type(result["operations"]) is int and
            type(result["delivered"]) is bool and type(charges) is dict)
    if result["plan"] is None:
        require(not result["delivered"] and result["totals"] is None and not charges
                and cost == result["operations"] == 0
                and result["status"] in ("invalid", "output_limit", "blocked"))
        return "N", 0
    require(result["status"] == "submitted" and result["operations"] == len(charges) == 7
            and isinstance(result["plan"], str) and re.fullmatch("[01]{7}", result["plan"])
            and all(type(v) is int and 1 <= v <= 7 for v in charges.values())
            and cost == sum(charges.values()) and 20 <= cost <= 36 and cost % 2 == 0)
    if not result["delivered"]:
        return "R", cost
    require(cost in (22, 34))
    return ("L" if cost == 22 else "H"), 0


def _panels(rows):
    tests = defaultdict(dict)
    last = 108
    for row in rows:
        keys(row, ("owner", "slot", "cell", "result"))
        slot = row["slot"]
        require(isinstance(slot, str) and re.fullmatch(r"formal-[0-9]{4}", slot)
                and last < int(slot[-4:]) <= 540)
        last = int(slot[-4:])
        owner = row["owner"]
        require(type(owner) is int and 1 <= owner <= 36)
        cell = row["cell"]
        require(type(cell) is list and len(cell) == 3 and all(type(x) is str for x in cell))
        p, arm, k = cell
        require(p in PRICES and arm in ("procedure", *STRATA) and k in PLACES
                and tuple(cell) not in tests[owner])
        tests[owner][tuple(cell)] = _outcome(row["result"])

    layers = {c: [] for c in STRATA}
    for cells in tests.values():
        controls = {arm for _, arm, _ in cells} - {"procedure"}
        require(len(controls) == 1 and len(cells) == 12)
        control = controls.pop()
        panel = {}
        for role, arm in zip(ROLES, ("procedure", control), strict=True):
            for p in PRICES:
                panel[role, p] = tuple(cells[p, arm, k] for k in PLACES)
        layers[control].append(panel)
    return layers


def _matrix(samples, levels):
    counts = Counter(samples)
    require(all(a in levels and b in levels for a, b in counts))
    return [[counts[a, b] for b in levels] for a in levels]


def _per_arm(rows, role):
    def outcomes(row, price):
        return tuple(state for state, _ in row[role, price])

    def mask(row, price):
        return tuple(int(k == "L") for k in outcomes(row, price))

    out = {}
    for p in PRICES:
        counts = Counter(outcomes(r, p) for r in rows)
        fees = [sum(r[role, p][i][1] for r in rows) for i in range(3)]
        out[p] = dict(outcomes=[counts[t] for t in TRIPLES], rejected_fees=fees)
    out["low_by_price"] = _matrix(((mask(r, "stable"), mask(r, "changed")) for r in rows), MASKS)
    return out


def _layer(rows):
    groups = {"both_stable_low": [], "remaining": []}
    for r in rows:
        clean = all(v == "L" for a in ROLES for v, _ in r[a, "stable"][:2])
        moves = tuple(tuple(v if v in "LH" else "X" for v, _ in r[a, "changed"][:2])
                      for a in ROLES)
        groups["both_stable_low" if clean else "remaining"].append(moves)
    pairs = {}
    for p in PRICES:
        pairs[p] = {}
        for i, position in enumerate(PLACES):
            samples = ((r["comparator", p][i][0], r["procedure", p][i][0]) for r in rows)
            pairs[p][position] = _matrix(samples, OUTCOMES)
    return dict(procedure=_per_arm(rows, "procedure"), comparator=_per_arm(rows, "comparator"),
                control_to_self=pairs, diagnostic={k: _matrix(v, CHANGES) for k, v in groups.items()})


def _json(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def anonymous_counts(rows, expected):
    """Private bridge after settlement. Do not pass a live stream or whole transport record."""
    layers = {c: _layer(records) for c, records in _panels(rows).items()}
    data = dict(layers=layers, no_success=expected["no_success"], no_workflow=expected["no_workflow"])
    require(_json(review(data)["science"]) == _json(expected))
    return data


def _kind(synthetic):
    require(type(synthetic) is bool)
    return "synthetic" if synthetic else "settled"


def encode(data, *, synthetic):
    review(data)
    return (_json(dict(format="order-v69", kind=_kind(synthetic), data=data)) + "\n").encode("utf8")


def _unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def decode(raw, *, synthetic):
    packet = json.loads(raw, object_pairs_hook=_unique)
    keys(packet, ("format", "kind", "data"))
    require(packet["format"] == "order-v69" and packet["kind"] == _kind(synthetic))
    review(packet["data"])
    return packet
