"""Offline control: relabel streams and move rows independently on fixed v47/v64 jobs."""

from copy import deepcopy
from itertools import product

from . import openness47_design as h
from .awm64_design import replica
from .rollup43_design import NAMES, display
from .rollup43_request import ORDERS
from .rollup_geometry import PLANS
from .schedule_offers import require


PANELS = tuple(product((0, 1), repeat=2))
# The same three disjoint exchanges map the old optimum A to its alternative B.
EXCHANGE = (2, 3, 0, 1, 4, 6, 5)


def relabel(names):
    require(sorted(names) == list(NAMES))
    return "".join(names[i] for i in EXCHANGE)


def presentation(group, job, rename, reorder):
    """Hold the practice history fixed. Recode a copy of the held-out job only."""
    require((rename, reorder) in PANELS)
    names = group["names"]
    swaps = dict(zip(names, relabel(names), strict=True))
    positions = [s["stream"] for s in job["streams"]]
    require("".join(positions) == group["view"])
    cell = deepcopy(job)
    source = {s["stream"]: s for s in cell["streams"]}
    if reorder:
        cell["streams"] = [source[swaps[x]] for x in positions]
    if rename:
        for row in cell["streams"]:
            row["stream"] = swaps[row["stream"]]
    return cell


def signature(values):
    """Four integer numerators. Divide by four for effects on the original scale."""
    require(set(values) == set(PANELS))
    terms = {}
    signs = dict(invariant=(0, 0), name=(1, 0), position=(0, 1), interaction=(1, 1))
    for key, (a, b) in signs.items():
        terms[key] = sum((-1)**(a*n + b*p) * v for (n, p), v in values.items())
    return terms


def _score(job, choice):
    bits = dict(zip(NAMES, choice, strict=True))
    streams = job["streams"]
    chosen = [s for s in streams if bits[s["stream"]] == "1"]
    amount = sum(s["amount"] for s in chosen)
    volume = sum(s["volume"] for s in chosen)
    bill = sum(s["prices"][ORDERS[int(bits[s["stream"]])]] for s in streams)
    accepted = amount == job["target"] and abs(volume-job["center"]) <= job["tolerance"]
    return amount, volume, bill, accepted


def qualify(group, width, changed):
    job = h.task(group, item=dict(width=width, changed=changed))
    names = group["names"]
    first = display(h.A, names)
    prior = dict(zip(NAMES, first, strict=True))
    reference = {bits: _score(job, display(bits, names)) for bits in PLANS}
    by_name, by_position, by_role = {}, {}, {}
    for n, p in PANELS:
        cell = presentation(group, job, n, p)
        mapping = relabel(names) if n else names
        benchmark = {bits: _score(cell, display(bits, mapping)) for bits in PLANS}
        require(reference == benchmark)
        legal = h.feasible(cell)
        require(len(legal) == width)
        a, b = display(h.A, mapping), display(h.B, mapping)
        require(legal[a] == (34 if changed else 22))
        require((b not in legal) if width == 1 else legal[b] == (22 if changed else 34))
        slots = {s["stream"]: prior[k] for s, k in zip(cell["streams"], group["view"], strict=True)}
        by_slot = "".join(slots[x] for x in NAMES)
        require(first == (b if n else a) and by_slot == (b if p else a))
        by_name[n, p] = 1 if first == a else -1
        by_position[n, p] = 1 if by_slot == a else -1
        by_role[n, p] = 1
    return {k: signature(v) for k, v in (("same_letters", by_name), ("same_rows", by_position),
                                        ("same_numeric_roles", by_role))}


def qualify_all():
    schedule = replica()["schedule"]
    totals = dict(sheets=len(schedule), presentations=0, evaluated_plans=0,
                  single_solution_presentations=0, multi_solution_presentations=0)
    for g in schedule:
        for width, changed in product(h.WIDTHS, (False, True)):
            patterns = qualify(g, width, changed)
            for policy, axis in (("same_letters", "name"), ("same_rows", "position"),
                                 ("same_numeric_roles", "invariant")):
                require(patterns[policy][axis] == 4 and sum(map(abs, patterns[policy].values())) == 4)
            totals["presentations"] += len(PANELS)
            totals["evaluated_plans"] += len(PANELS) * len(PLANS)
            kind = "single" if width == 1 else "multi"
            totals[kind + "_solution_presentations"] += len(PANELS)
    return totals
