"""How many of the same histories satisfy a pattern across all three layouts?

Bound counts from anonymous two- and four-way margins only. The three-event
calculation is sharp for those margins. Intersections of more events are outer
bounds, not necessarily sharp. No row join, new release field, or hypothesis test.
"""
from argparse import ArgumentParser
from itertools import combinations
import json
from pathlib import Path

from .rollup_context_public import decode, validate
from .rollup_context_review import FOUR, LAYOUTS, STARTS


def _interval(lo, hi):
    if not 0 <= lo <= hi:
        raise ValueError("Incompatible overlapping margins")
    return lo, hi


def three(n, singles, pairs):
    """Sharp range of |ABC|. Pairs in AB, AC, BC order."""
    a, b, c = singles
    ab, ac, bc = pairs
    if not all(type(x) is int and 0 <= x <= n for x in (n, a, b, c, ab, ac, bc)):
        raise ValueError("Invalid count")
    return _interval(max(0, ab + ac - a, ab + bc - b, ac + bc - c),
                     min(ab, ac, bc, n - a - b - c + ab + ac + bc))


def _shared(n, pairs, left4, right4):
    """Both four-way events require the same two outcomes at near."""
    common = pairs["near"]
    if not (0 <= common <= n and 0 <= left4 <= min(pairs["compact"], common)
            and 0 <= right4 <= min(pairs["early"], common)):
        raise ValueError("Inconsistent common layout")
    return _interval(max(0, left4 + right4 - common), min(left4, right4))


def _layout(summary, layout, wanted):
    arms = (*FOUR, "facts")
    sizes = {a: summary["arms"][a]["layouts"][layout]["counts"][wanted[a]] for a in arms}
    pairs = [summary["contrasts"][layout][a + "_minus_" + b]["transitions"][wanted[a]][wanted[b]]
             for a, b in combinations(arms, 2)]
    return sizes, pairs


def _pattern(data, price, self_bits, control_bit):
    """A bit denotes a specific delivered action. No delivery never matches."""
    n = data["summary"]["histories"]
    panel = data["summary"]["by_price"][price]
    group, demo = FOUR
    targets = dict(zip(LAYOUTS, self_bits, strict=True))
    sizes, joint, agreed, wanted = {}, {}, {}, {}
    for layout in LAYOUTS:
        codes = {group: targets[layout], demo: control_bit, "facts": control_bit}
        wanted[layout] = {k: "old" if bit == "1" else "other" for k, bit in codes.items()}
        sizes[layout], pairs = _layout(panel, layout, wanted[layout])
        agreed[layout] = pairs[0]
        joint[layout] = three(n, sizes[layout].values(), pairs)

    # Same material at all three layouts, using all three movement tables.
    along = {}
    for arm in (*FOUR, "facts"):
        moves = panel["arms"][arm]["moves"]
        pairs = [moves[a + "_minus_" + b]["transitions"][wanted[a][arm]][wanted[b][arm]]
                 for a, b in combinations(LAYOUTS, 2)]
        along[arm] = three(n, [sizes[l][arm] for l in LAYOUTS], pairs)

    counts = [data["four_choices"][price][l][targets[l] + targets["near"] + 2 * control_bit]
              for l in STARTS]
    shared = _shared(n, agreed, *counts)
    both = [along[a][0] - sum(sizes[l][a] - agreed[l] for l in LAYOUTS) for a in FOUR]
    six = _interval(max(shared[0], *both),
                    min(shared[1], along[group][1], along[demo][1]))

    # Remove, at most, the histories that may lose a required fact-only delivery.
    # Alternatively start with any single material and remove its exceptions.
    lo = max(0, six[0] + along["facts"][0] - n,
             six[0] - sum(agreed[l] - joint[l][0] for l in LAYOUTS),
             *(minimum - sum(sizes[l][a] - joint[l][0] for l in LAYOUTS)
               for a, (minimum, _) in along.items()))
    hi = min(six[1], along["facts"][1], *(x[1] for x in joint.values()))
    return dict(procedure=along[group], with_actions=six, with_both_controls=_interval(lo, hi))


def ranges(packet, *, synthetic):
    """Controls must always deliver at minimum cost. Count histories, not jobs."""
    validate(packet, synthetic=synthetic)
    data = packet["data"]
    n = data["summary"]["histories"]
    stable = _pattern(data, "stable", "111", "1")["with_both_controls"]
    profiles = {}
    for code in ("111", "110", "001", "000"):
        profile = _pattern(data, "changed", code, "0")
        lo, hi = profile["with_both_controls"]
        profile["also_stable_optimal"] = _interval(max(0, lo + stable[0] - n), min(hi, stable[1]))
        profiles[code] = profile
    return dict(stable_all_optimal=stable, changed=profiles)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--synthetic", action="store_true")
    group.add_argument("--settled", action="store_true")
    args = parser.parse_args()
    packet = decode(args.summary.read_bytes(), synthetic=args.synthetic)
    result = ranges(packet, synthetic=args.synthetic)
    print(json.dumps({"kind": packet["kind"], **result}, sort_keys=True))


if __name__ == "__main__":
    main()
