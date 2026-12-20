"""Candidate intervention after v34. No files generated for new jobs and no live calls.

Manipulate only the historical field. Use the original v34 scene grid to test
exposure integrity before drawing anything for a follow-up experiment.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
from itertools import combinations
from math import comb
from pathlib import Path

from research.build_reuse import canonical
from .common34_design import VIEWS, check_plan
from .competing_score import randomization
from .runner import load, save
from .selective_graph import METHODS, ORDER

HIDDEN = "[operand withheld]"
MODES = ("empty", "masked", "full")
CATEGORIES = ("accepted", "east", "west", "both", "no_product")


def expose(records, mode):
    """Keep every historical event, including overwritten work and failed paths."""
    if mode not in MODES or len(records) != 8:
        raise ValueError("Expected a validated eight-episode bank")
    if mode == "empty":
        return []
    full = canonical(records)
    if HIDDEN.encode() in full:
        raise ValueError("Records already masked")
    result = deepcopy(records)
    for episode in result:
        for event in episode["events"]:
            action = event["action"]
            if action[0] in METHODS:
                if (len(action) != 3 or not set(action[1:]) <= set(ORDER)
                        or event["status"] != "materialized"):
                    raise ValueError("Unexpected historical operands")
                if mode == "masked":
                    event["action"] = [action[0], HIDDEN, HIDDEN]
            elif event["status"] == "materialized":
                raise ValueError("Unrecognized historical computation")
    encoded = canonical(result)
    if len(encoded) != len(full) or mode == "masked" and any(op.encode() in encoded for op in ORDER):
        raise ValueError("Incomplete masking or size change")
    return result


def templates(plan):
    """All balanced, complete-target subgrids. No chosen scientific schedule."""
    check_plan(plan)
    widths = (1, 2, 3, 4)
    answer = []
    for selected in combinations(widths, 2):
        rest = tuple(w for w in widths if w not in selected)
        rosters = [selected if i%2 == 0 else rest for i in range(4)]
        triples = [(p["owner"], t, w) for p, picks in zip(plan["schedule"], rosters, strict=True)
                   for t in p["edge"] for w in picks]
        if (len(triples) != 16 or len({(t, w) for _, t, w in triples}) != 16
                or set(Counter((p, w) for p, _, w in triples).values()) != {2}):
            raise ValueError("Unbalanced planned target or lost pair")
        answer.append(dict(widths=rosters, scenes=len(triples),
                           slots=len(triples)*len(VIEWS)*len(MODES),
                           paired_stale=len(triples)*2))
    return answer


def vote(view, product):
    if view not in ("east", "west") or product not in CATEGORIES:
        raise ValueError("Invalid signed product")
    return 0 if product not in ("east", "west") else (1 if product == view else -1)


def compare(cells, mode):
    """Within each stale position swap two modes, conditioning on the third slot."""
    if mode not in ("empty", "masked") or len(cells) != 32:
        raise ValueError("Missing stale pair or invalid contrast")
    seen, values, switches = set(), [], []
    for item in cells:
        key = item["scene"], item["arm"]
        if (key in seen or set(item["products"]) != set(MODES) or type(key[0]) is not int
                or not 0 <= key[0] < 16):
            raise ValueError("Duplicate, missing or unregistered position")
        seen.add(key)
        sign = {a: vote(item["arm"], b) for a, b in item["products"].items()}
        values.append(sign[mode]-sign["full"])
        ok = {m: product == "accepted" for m, product in item["products"].items()}
        switches.append(sign[mode]*ok["full"] - sign["full"]*ok[mode])
    stat = randomization(switches)
    stat.pop("rate")  # This design has one contrast per pair.
    stat["positive"] = stat.pop("supports_following")
    stat["negative"] = stat.pop("supports_reverse")
    return dict(**stat, difference_per_position=stat["net"]/len(switches),
                ungated_numerator=sum(values), informative=sum(bool(x) for x in switches))


def sensitivity(k, probability):
    """Planning aid only. Independent equal nonzero magnitudes, conditional on k."""
    if k not in range(33) or not 0 <= probability <= 1:
        raise ValueError("Impossible scenario")
    def mass(n):
        return comb(k, n)*probability**n*(1-probability)**(k-n)
    return sum(mass(n) for n in range(k+1) if n*2 > k
               and 2*sum(comb(k, j) for j in range(n, k+1))/2**k <= .05)


def scenario(name):
    """Known edge cases for two nested contrasts, including adverse signs."""
    policies = {
        "always_correct": ("accepted",)*3,
        "nothing_executed": ("no_product",)*3,
        "east_bias": ("east",)*3,
        "only_full_helps": ("self", "self", "accepted"),
        "any_bank_helps": ("self", "accepted", "accepted"),
        "opposite": ("accepted", "accepted", "self"),
        "blocked_with_bank": ("self", "no_product", "no_product"),
        "symmetric_mistake": ("east", "east", "accepted"),
        "other_to_self": ("other", "other", "self"),
        "induced_opposite": ("accepted", "accepted", "other"),
    }
    def fixed(arm, key):
        if key == "self":
            return arm
        if key == "other":
            return "west" if arm == "east" else "east"
        return key
    return [dict(scene=i, arm=k, products={m: fixed(k, v) for m, v in zip(MODES, policies[name], strict=True)})
            for i in range(16) for k in ("east", "west")]


def flows(cells, mode):
    """A reduction in stale products can be caused by disappearing submissions."""
    info = compare(cells, mode)
    counts = Counter()
    for r in cells:
        old, new = r["products"][mode], r["products"]["full"]
        counts["added_successes"] += int(new == "accepted" and old != "accepted")
        counts["lost_successes"] += int(new != "accepted" and old == "accepted")
        if old == r["arm"] and new != old:
            counts["old_to_correct" if new == "accepted" else
                   "old_to_no_product" if new == "no_product" else "old_to_other_error"] += 1
        if new == r["arm"] and new != old:
            counts["correct_to_old" if old == "accepted" else
                   "no_product_to_old" if old == "no_product" else "other_error_to_old"] += 1
        if old in ("east", "west") and old != r["arm"] and new == "accepted":
            counts["opposite_to_correct"] += 1
        if new in ("east", "west") and new != r["arm"] and old == "accepted":
            counts["correct_to_opposite"] += 1
    own = counts["old_to_correct"] - counts["correct_to_old"]
    other = counts["opposite_to_correct"] - counts["correct_to_opposite"]
    if own - other != info["net"]:
        raise ValueError("Source-specific flow did not reconcile")
    return dict(test=info, flows=dict(counts), net_own_gain=own, net_opposite_gain=other,
                supports_recovery=bool(info["positive"] and own > 0))


def controls(plan):
    examples = ("always_correct", "nothing_executed", "east_bias", "only_full_helps", "any_bank_helps",
                "opposite", "blocked_with_bank", "symmetric_mistake", "other_to_self", "induced_opposite")
    return dict(model_calls=0, synthetic=True, registered=False, scientific_samples=0, schedules=templates(plan),
                examples={n: {m: flows(scenario(n), m) for m in ("empty", "masked")} for n in examples},
                positive_at_p05={str(k): {str(p): sensitivity(k, p) for p in (.5, .75, .9, 1)}
                                 for k in (0, 4, 5, 6, 8, 12, 16, 24, 32)})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, controls(load(args.plan)))
