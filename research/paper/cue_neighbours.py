"""Descriptive, fixed-price neighbourhoods of costly choices in v65 and v66.

A vertex is a triple (facts, procedure, rule demonstration). Each entry is
the paid cost if delivered, or None for a known non-delivery. Unknown
responses are ineligible for this analysis. Never export the input grids.
"""
from collections import Counter
from itertools import product
from typing import NamedTuple


PRICES = ("original", "repriced")
LABELS = ("neutral", "record", "method")
ARMS = ("facts", "procedure", "awm_rule")
SQUARE = tuple(product(range(2), repeat=2))
BINS = ("name_only", "other_only", "both", "neither", "incomplete", "control_costly")
SCOPES = ("strict", "same_starts", "procedure")
LOW = (22, 22, 22)
LOSS = (22, 34, 22)


class Neighbours(NamedTuple):
    origin: tuple
    renamed: tuple
    other: tuple


def check_cells(grid, keys):
    if set(grid) != set(keys):
        raise ValueError("missing or unexpected vertex")
    for vertex in grid.values():
        if not isinstance(vertex, tuple) or len(vertex) != 3:
            raise ValueError("expected three arms in order")
        if any(x is not None and (type(x) is not int or x not in (22, 34)) for x in vertex):
            raise ValueError("expected a two-solution delivery or known non-delivery")


def classify(trio, *, scope):
    """Classify the two ONE-factor neighbours of the same expensive choice."""
    if scope not in SCOPES:
        raise ValueError("unknown control requirement")
    origin, renamed, other = trio
    if origin[1] != 34 or (scope != "procedure" and origin != LOSS):
        return None
    if renamed[1] is None or other[1] is None:
        return "incomplete"
    if scope == "strict":
        if None in renamed or None in other:
            return "incomplete"
        if any(t[0] != 22 or t[2] != 22 for t in (renamed, other)):
            return "control_costly"
    return {
        (22, 34): "name_only", (34, 22): "other_only",
        (22, 22): "both", (34, 34): "neither",
    }[renamed[1], other[1]]


def summary(grids, prices, *, scope):
    totals = Counter()
    people = {k: set() for k in BINS}
    aligned = Counter()
    for owner, grid in grids.items():
        for price in prices:
            for name, other in SQUARE:
                trio = Neighbours(grid[price, name, other],
                                  grid[price, 1 - name, other],
                                  grid[price, name, 1 - other])
                key = classify(trio, scope=scope)
                if key is None:
                    continue
                totals[key] += 1
                people[key].add(owner)
                # The old cue points to the costly solution iff its bit
                # differs from the price bit. Never infer this from the bill.
                if key == "name_only" and name != price:
                    aligned[key] += 1
                if key == "other_only" and other != price:
                    aligned[key] += 1
    counts = {k: totals[k] for k in BINS}
    return {
        "origins": sum(counts.values()),
        "distinct_histories": len(set().union(*people.values())),
        "cells": counts,
        "histories": {k: len(v) for k, v in people.items()},
        "aligned": {k: aligned[k] for k in BINS[:2]},
    }, people


def all_labels(tags):
    """Strict loss for every label, with all three original-price bills low."""
    check_cells(tags, product(range(2), LABELS))
    return all(tags[0, tag] == LOW and tags[1, tag] == LOSS for tag in LABELS)


def summarize(relabel, fields, tags):
    owners = set(tags)
    if not owners or set(relabel) != owners or set(fields) != owners:
        raise ValueError("inconsistent history sets")
    label_hit = {i for i in owners if all_labels(tags[i])}
    out = {"histories": len(owners), "all_labels": len(label_hit)}
    for version, grids in (("v65", relabel), ("v66", fields)):
        for grid in grids.values():
            check_cells(grid, product(range(2), repeat=3))
        out[version] = {}
    for scope in SCOPES:
        events = []
        for version, grids in (("v65", relabel), ("v66", fields)):
            both, event = summary(grids, (0, 1), scope=scope)
            out[version][scope] = {
                "pooled": both,
                **{p: summary(grids, [i], scope=scope)[0]
                   for i, p in enumerate(PRICES)},
            }
            events.append(event)
        if scope == "same_starts":
            continue
        out[scope + "_overlap"] = {}
        for k in BINS[:2]:
            a, b = (e[k] for e in events)
            out[scope + "_overlap"][k] = {
                "both": len(a & b),
                "v65_labels": len(a & label_hit),
                "v66_labels": len(b & label_hit),
                "both_labels": len(a & b & label_hit),
            }
    return out
