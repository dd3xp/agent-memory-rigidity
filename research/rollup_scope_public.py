"""Release boundary for v67. Validate anonymous counts without importing run code."""

import json
from math import isfinite

from .rollup_scope_review import ARMS, LABELS, PRICES, STATES, review


PAIRS = ("method_minus_record", "neutral_minus_record", "method_minus_neutral")
LEVELS = ("-2", "-1", "0", "1", "2")


def _need(condition):
    if not condition:
        raise ValueError("Invalid v67 aggregate or data mode")


def _keys(obj, names):
    _need(type(obj) is dict and set(obj) == set(names))


def _integer(value):
    _need(type(value) is int)


def _pair(item):
    _keys(item, ("joint", "left_only_old", "right_only_old", "left_extra_cost", "transitions"))
    for key in ("joint", "left_only_old", "right_only_old"):
        _integer(item[key])
    if item["left_extra_cost"] is not None:
        _integer(item["left_extra_cost"])
    # The independent reviewer checks every entry and both margins.
    _keys(item["transitions"], STATES)


def _cell(item):
    _keys(item, ("counts", "rejected_cost", "delivered_cost"))
    _keys(item["counts"], STATES)
    for name in STATES:
        _integer(item["counts"][name])
    _integer(item["delivered_cost"])
    _integer(item["rejected_cost"])
    rejected = item["counts"]["rejected"]
    # Every submitted plan pays for seven operations, each costing 1 to 7.
    _need(7 * rejected <= item["rejected_cost"] <= 49 * rejected)


def _contrast(item, ranges, focus, facts):
    _keys(item, ("four_delivered", "counts", "total", "old_count_bounds",
                 "worst_adjusted", "sign_reference", "adjusted"))
    _integer(item["four_delivered"])
    _keys(item["counts"], LEVELS)
    for name in LEVELS:
        _integer(item["counts"][name])
    for key in ("worst_adjusted", "sign_reference", "adjusted"):
        p = item[key]
        _need(p is None or (type(p) in (int, float) and isfinite(p) and 0 <= p <= 1))
    if item["total"] is not None:
        _integer(item["total"])
    _need(type(ranges) is list and 1 <= len(ranges) <= 15)
    for entry in ranges:
        _need(type(entry) is list and len(entry) == 3)
        _need(all(type(x) is int for x in entry))
    spans = [(lo, hi) for lo, hi, _ in ranges]
    _need(spans == sorted(set(spans)))

    # Recompute the extreme totals independently from the four cell margins.
    # A missing choice contributes either 0 or its signed coefficient.
    lo = hi = 0
    for arm, sign in ((focus, 1), (facts, -1)):
        for tag, coefficient in (("method", sign), ("record", -sign)):
            c = arm["labels"][tag]["counts"]
            uncertain = 32 - c["old"] - c["other"]
            lo += coefficient*c["old"] + min(0, coefficient*uncertain)
            hi += coefficient*c["old"] + max(0, coefficient*uncertain)
    _need(item["old_count_bounds"] == [lo, hi])
    for value in item["old_count_bounds"]:
        _integer(value)
    a, b = (arm["pairs"]["method_minus_record"]["joint"] for arm in (focus, facts))
    _need(max(0, a+b-32) <= item["four_delivered"] <= min(a, b))


def validate(packet, *, synthetic):
    """Fail closed on extra fields, including unrecognized per-history content."""
    _keys(packet, ("format", "kind", "data"))
    _need(type(synthetic) is bool and packet["format"] == "scope-v67")
    _need(packet["kind"] == ("synthetic" if synthetic else "settled"))
    data = packet["data"]
    _keys(data, ("summary", "ranges"))
    summary = data["summary"]
    _keys(summary, ("assigned", "histories", "observed", "by_price", "stable_by_changed"))
    for key in ("assigned", "histories", "observed"):
        _integer(summary[key])
    _keys(summary["stable_by_changed"], ARMS)
    _keys(summary["by_price"], PRICES)
    _keys(data["ranges"], PRICES)
    for price in PRICES:
        part = summary["by_price"][price]
        _keys(part, ("arms", "procedure_minus_rule", "vs_facts", "neutral_directions"))
        _keys(part["arms"], ARMS)
        _keys(part["procedure_minus_rule"], LABELS)
        _keys(part["vs_facts"], ARMS[1:])
        _keys(data["ranges"][price], ARMS[1:])
        for tag in LABELS:
            _pair(part["procedure_minus_rule"][tag])
        for arm in part["arms"].values():
            _keys(arm, ("labels", "pairs"))
            _keys(arm["labels"], LABELS)
            _keys(arm["pairs"], PAIRS)
            for label in arm["labels"].values():
                _cell(label)
            for pair in arm["pairs"].values():
                _pair(pair)
        for name in ARMS[1:]:
            _contrast(part["vs_facts"][name], data["ranges"][price][name],
                      part["arms"][name], part["arms"]["facts"])
    checked = review(data)
    _need(synthetic or summary["observed"] == 576)
    return checked


def encode(data, *, synthetic):
    packet = dict(format="scope-v67", kind="synthetic" if synthetic else "settled", data=data)
    validate(packet, synthetic=synthetic)
    return (json.dumps(packet, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf8")


def _unique(items):
    obj = dict(items)
    _need(len(obj) == len(items))
    return obj


def decode(raw, *, synthetic):
    packet = json.loads(raw, object_pairs_hook=_unique)
    validate(packet, synthetic=synthetic)
    return packet
