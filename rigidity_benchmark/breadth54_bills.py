"""Diagnostic only. Compare the same accepted choices under both numerical tariffs."""

from collections import Counter
from itertools import product

from . import breadth54_design as design
from .breadth54_score import ARMS, OPEN, WIDE, panels


def legal_prices(spec, groups):
    options = [spec["options"][group] for group in groups]
    return {tuple(item[0] for item in triple): sum(item[2] for item in triple)
            for triple in product(*options)
            if abs(sum(item[1] for item in triple)) <= spec["max_abs_error"]}


def key(outcome, groups):
    if not outcome["accepted"]:
        return None
    return tuple(outcome["choices"][name] for name in groups)


def price_matrix(choices, tariffs):
    """Rows select choices from flat or split. Columns evaluate them at flat or split prices."""
    return [[price[p]-price[f] for price in tariffs] for p, f in choices]


def bridge(matrix):
    # Average both orders of changing selected triples and price schedules.
    (aa, ab), (ba, bb) = matrix
    return dict(net=bb-aa, twice_repricing=(ab-aa)+(bb-ba), twice_selection=(ba-aa)+(bb-ab))


def matched_bills(plan, report):
    n = len(panels(plan, report))
    if not n:
        return []
    rows = {(x["owner"], x["width"], x["changed"], x["split"], x["arm"]): x["outcome"]
            for x in report["rows"]}
    groups = [g for g, e in zip(plan["schedule"], report["enrollment"], strict=True) if e["admitted"]]
    tables = []
    for changed in (False, True):
        for widths in (OPEN[:1], WIDE):
            totals = [[0, 0], [0, 0]]
            available = Counter()
            kept = Counter()
            cheaper = Counter()
            for g, w in product(groups, widths):
                choices, tariffs = [], []
                for split in (False, True):
                    spec = design.job(g, dict(width=w, changed=changed, split=split))
                    prices = legal_prices(spec, g["groups"])
                    selection = []
                    for arm in ARMS:
                        obs = rows[g["owner"], w, changed, split, arm]
                        choice = key(obs, g["groups"])
                        if choice is not None and prices[choice] != obs["cost"]:
                            raise ValueError("Price mismatch")
                        selection.append(choice)
                    choices.append(selection)
                    tariffs.append(prices)
                flat, split = tariffs
                if (len(flat) != w or flat.keys() != split.keys()
                        or Counter(split[x]-flat[x] for x in flat) != Counter({0: 10, 3: (w-10)//2, -3: (w-10)//2})):
                    raise ValueError("Incompatible offer sets")
                for i, arm in enumerate(ARMS):
                    x, y = choices[0][i], choices[1][i]
                    if x is not None and y is not None:
                        available[arm] += 1
                        kept[arm] += int(x == y)
                        cheaper[arm] += int(split[y] < flat[y])
                if any(None in pair for pair in choices):
                    continue
                available["all"] += 1
                unit = price_matrix(choices, tariffs)
                for i, j in product(range(2), repeat=2):
                    totals[i][j] += unit[i][j]
            tables.append(dict(changed=changed, widths=list(widths), opportunities=n*len(widths),
                               complete=available["all"], price_gaps=totals if available["all"] else None,
                               decomposition=bridge(totals) if available["all"] else None,
                               arms={a: dict(both_delivered=available[a], exact_same=kept[a],
                                             selected_discounted=cheaper[a]) for a in ARMS}))
    return tables
