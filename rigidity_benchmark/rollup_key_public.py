"""Fixed-schema release and anonymous arithmetic checks for closed v66 results.

The public checks validate accounting identities. Only the separate private
custody process can establish which calls were made and how rows were paired.
"""

import json

from .rollup_key_ambiguity import audit
from .rollup_key_invoice import ARMS, check, match, rebuild
from .rollup_key_margins import (
    POINTERS, TAGS, conditions, counts, delivered, fields, margins, number, tests_from_counts,
)
from .rollup_key_profiles import PROFILES, summarize
from .rollup_key_recount import AXES, PAIRS, PRICES, _decision, reconcile


STUDY = "rollup-streams-publish-keys-v66"
LABELS = tuple(a+"_vs_"+b for a, b in PAIRS)
SIDES = ("focus", "reference")


def _intersection(n, a, b):
    return number(n, min(a, b), max(0, a+b-32))


def _coverage(n, cells):
    sizes = [delivered(c) for c in cells]
    return number(n, min(sizes), max(0, 32*(1-len(sizes))+sum(sizes)))


def _profile_arm(data, cells):
    fields(data, ("complete", "incomplete", "other_complete", "all_submitted", "all_untranslated",
                  "prices", "profiles"))
    ordered = [cells[p][c] for p, c in POINTERS.values()]
    n = _coverage(data["complete"], ordered)
    number(data["incomplete"], 32-n, 32-n)
    absent = [x["not_submitted"] for x in ordered]
    submitted = number(data["all_submitted"], 32-max(absent), max(n, 32-sum(absent)))
    possible = [r["cheap"] if k == "neither" else r["costly"] if k == "key_only"
                else r["matched_rejections"] for p in PRICES for k, r in cells[p].items()]
    number(data["all_untranslated"], min(submitted-n, min(possible)), max(0, sum(possible)-7*32))
    fields(data["prices"], PRICES)
    fields(data["profiles"], PROFILES)
    for price in PRICES:
        part = data["prices"][price]
        fields(part, ("complete", "matches"))
        complete = _coverage(part["complete"], cells[price].values())
        fields(part["matches"], PROFILES)
        for value in part["matches"].values():
            number(value, complete)
        role = "numeric_a" if price == "original" else "numeric_b"
        check(part["matches"][role] == part["matches"]["cheap"], "Fixed role at this price")
    _intersection(n, *(data["prices"][p]["complete"] for p in PRICES))
    exact = 0
    for name, expected in PROFILES.items():
        item = data["profiles"][name]
        fields(item, ("both", "original_only", "repriced_only", "neither", "disagreements"))
        check(sum(number(item[k], n) for k in item if k != "disagreements") == n, "Profile denominator")
        gaps = item["disagreements"]
        check(type(gaps) is list and len(gaps) == 9 and sum(number(v, n) for v in gaps) == n
              and gaps[0] == item["both"], "Invalid profile distances")
        exact += gaps[0]
        lo = hi = 0
        for i, row in enumerate(ordered):
            price_sign = 1 if i < 4 else -1
            misses = row["costly" if expected[i] == price_sign else "cheap"]
            lo += max(0, misses-(delivered(row)-n))
            hi += min(n, misses)
        check(lo <= sum(i*v for i, v in enumerate(gaps)) <= hi, "Distances disagree with cell margins")
        for price in PRICES:
            part = data["prices"][price]
            _intersection(item["both"]+item[price+"_only"], n, part["matches"][name])
            check(part["matches"][name] - item["both"] - item[price+"_only"] <= part["complete"]-n,
                  "Too many matches outside complete histories")
    check(number(data["other_complete"], n)+exact == n, "Exact profile counts")
    a, b = (data["profiles"][r]["disagreements"] for r in ("numeric_a", "numeric_b"))
    check(a == b[::-1], "Complementary physical roles")


def _profile_pair(data, left, right):
    fields(data, ("joint", "omitted", "matches"))
    n = _intersection(data["joint"], left["complete"], right["complete"])
    number(data["omitted"], 32-n, 32-n)
    fields(data["matches"], PROFILES)
    for name, row in data["matches"].items():
        check(counts(row, ("both", "neither", "focus_only", "reference_only"), n) == n,
              "Paired profile counts")
        for side, arm in zip(SIDES, (left, right), strict=True):
            selected = row["both"]+row[side+"_only"]
            check(0 <= arm["profiles"][name]["both"]-selected <= arm["complete"]-n, "Profile margin")
    return n


def _bills(bills, price, arms, complete):
    # Recover how many of the paired ties can have been expensive for both.
    low = high = joint = up = down = 0
    for tag in TAGS:
        fields(bills[tag], PRICES)
        row = bills[tag][price]
        fields(row, ("joint", "higher", "lower", "same", "net"))
        a, b = (arm[price][tag] for arm in arms)
        n = _intersection(row["joint"], delivered(a), delivered(b))
        h, l, s = (number(row[k], n) for k in ("higher", "lower", "same"))
        check(n >= complete and h+l+s == n, "Joint cell count")
        match(row["net"], 12*(h-l) if n else None, "Incorrect matched charge")
        ra, rb = a["costly"]-h, b["costly"]-l
        lo = max(0, ra-delivered(a)+n, rb-delivered(b)+n)
        hi = min(s, ra, rb)
        check(lo <= hi, "Infeasible expensive ties")
        low += lo
        high += hi
        joint += n
        up += h
        down += l
    return joint, up, down, low, high


def _spending(data, bills, price, arms, complete):
    joint, up, down, low, high = _bills(bills, price, arms, complete)
    parts = ("both", "focus_only", "reference_only", "neither")
    fields(data, (*parts, "all", "focus_rejected_charges", "reference_rejected_charges"))
    for tag in (*parts, "all"):
        item = data[tag]
        fields(item, ("count", *SIDES))
        size = number(item["count"], 128)
        for side in SIDES:
            check(number(item[side], 36*size) % 2 == 0, "Invalid subtotal")
    for k in ("count", *SIDES):
        check(sum(data[t][k] for t in parts) == data["all"][k], "Missing spending partition")
    check(data["all"]["count"] == 128 and data["both"]["count"] == joint, "Inconsistent join")
    for side, other, cells in zip(SIDES, reversed(SIDES), arms, strict=True):
        total = sum(delivered(c) for c in cells[price].values())
        high_count = sum(c["costly"] for c in cells[price].values())
        rejected = sum(c["rejected_charges"] for c in cells[price].values())
        match(data[side+"_rejected_charges"], rejected, "Rejected charges")
        check(data[side+"_only"]["count"] == total-joint, "Unmatched delivery count")
        check(data["all"][side] == 22*total+12*high_count+rejected, "Gross spending")
        check(data["neither"][side]+data[other+"_only"][side] == rejected, "Failed charge partition")
    left, right = (data["both"][s] for s in SIDES)
    residue = left-22*joint-12*up
    check(left-right == 12*(up-down) and residue % 12 == 0 and low <= residue//12 <= high,
          "Joint spending outside cell bounds")


def _link(moves, axis, bounds):
    fields(moves, ("joint", "incomplete", *(s+"_"+k for s in SIDES for k in
            ("changed_fields", "a_to_b", "b_to_a", "same_role"))))
    n = number(moves["joint"], sum(min(x, y) for x, y in bounds),
               sum(max(0, x+y-32) for x, y in bounds))
    number(moves["incomplete"], 32*len(bounds)-n, 32*len(bounds)-n)
    for side in SIDES:
        forward, back, same = (number(moves[side+"_"+k], n) for k in ("a_to_b", "b_to_a", "same_role"))
        check(forward+back+same == n, "Edge direction denominator")
        # Flipping the key exchanges the two admissible vectors. Flipping
        # the price or stream alone leaves the field-to-role map intact.
        expected = same if axis == "key" else forward+back
        match(moves[side+"_changed_fields"], expected, "Raw field switch disagrees with role change")


def _edges(data, joint):
    edges, split = data["edges"], data["edges_by_price"]
    fields(edges, AXES)
    fields(split, PRICES)
    for price in PRICES:
        fields(split[price], ("name", "key"))
    sizes = [data["bills"][tag][price]["joint"] for price, tag in POINTERS.values()]
    check(8*joint <= sum(sizes) <= 7*32+joint, "Joint history coverage")
    for axis, bit in zip(AXES, (4, 2, 1), strict=True):
        bounds = [(n, sizes[i+bit]) for i, n in enumerate(sizes) if not (i & bit)]
        _link(edges[axis], axis, bounds)
        check(edges[axis]["joint"] >= 4*joint, "Edges omit a complete history")
        if axis != "price":
            for j, p in enumerate(PRICES):
                _link(split[p][axis], axis, bounds[2*j:2*j+2])
                check(split[p][axis]["joint"] >= 2*joint, "Incomplete price split")
            for k, total in edges[axis].items():
                check(total == sum(split[p][axis][k] for p in PRICES), "Edge margins")


def verify_summary(data, *, synthetic):
    """Reject foreign keys, invalid proportions and impossible cross-table margins."""
    fields(data, ("study", "synthetic", "cells", "votes", "science", "spending", "overlaps", "profiles"))
    check(type(synthetic) is bool and data["synthetic"] is synthetic and data["study"] == STUDY, "Wrong study")
    cells, scores, profiles = data["cells"], data["science"], data["profiles"]
    fields(profiles, ("histories", "conditions", "comparisons"))
    number(profiles["histories"], 32, 32)
    fields(profiles["conditions"], ARMS)
    fields(scores, ("assigned", "observed", "histories", "conditions", "comparisons", "conclusion"))
    for name, n in (("assigned", 768), ("observed", 768), ("histories", 32)):
        number(scores[name], n, n)
    match(scores["conditions"], conditions(cells), "Arm and price summaries")
    for arm in ARMS:
        _profile_arm(profiles["conditions"][arm], cells[arm])
    for obj in (scores["comparisons"], data["spending"], profiles["comparisons"]):
        fields(obj, LABELS)
    fields(data["votes"], LABELS[:2])
    for label, (left, right) in zip(LABELS, PAIRS, strict=True):
        pair = scores["comparisons"][label]
        fields(pair, ("tests", "bills", "edges", "edges_by_price"))
        fields(pair["bills"], TAGS)
        fields(data["spending"][label], PRICES)
        arms = (cells[left], cells[right])
        joint = _profile_pair(profiles["comparisons"][label], profiles["conditions"][left],
                              profiles["conditions"][right])
        for price in PRICES:
            _spending(data["spending"][label][price], pair["bills"], price, arms, joint)
        _edges(pair, joint)
        tests = tests_from_counts(data["votes"][label], *arms, joint) if left == "procedure" else {}
        match(pair["tests"], tests, "Sign tests, contrasts or sensitivity")
    match(scores["conclusion"], _decision(scores["comparisons"]), "Unexpected conclusion")
    match(data["overlaps"], audit(scores), "Price overlap bounds")


def release(groups, seed, rows, science, *, synthetic):
    """Only pass authenticated, settled rows or explicitly synthetic fixtures."""
    checked = reconcile(groups, seed, rows, science)
    cells, votes = margins(rebuild(groups, seed, rows))
    result = dict(study=STUDY, synthetic=synthetic, cells=cells, votes=votes, science=science,
                  profiles=summarize(groups, seed, rows), **checked)
    verify_summary(result, synthetic=synthetic)
    return result


def parse_summary(raw, *, synthetic):
    """Reject duplicate JSON keys before validating the fixed set of numeric tables."""
    def unique(items):
        result = dict(items)
        check(len(items) == len(result), "Repeated JSON field")
        return result

    def invalid(_):
        raise ValueError("Invalid JSON number")

    try:
        report = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
        verify_summary(report, synthetic=synthetic)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        raise ValueError("Invalid anonymous v66 release") from None
    return report
