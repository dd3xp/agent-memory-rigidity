"""Separate total solution count from local repairs on the same event streams.

Each streaming operation releases a pair of scalar records with the same visibility
and update order. The acceptance rule fixes the amount and allows a tolerance on
volume. A vertex is a complete plan, not a time step in an agent trace.
"""
from argparse import ArgumentParser
from fractions import Fraction
from pathlib import Path

from .rollup_geometry import PLANS, distances, invert, neighbors, release
from .runner import save


AMOUNTS = (2, 2, 5, 7, 8, 11, 18)
VOLUMES = {"width": (3, 1, 5, 3, 1, 8, 7), "repairs": (3, 1, 2, 7, 5, 4, 6)}
CENTER = 14
ANCHORS = {"A": "1001010", "B": "0011100"}
# Two different old ledgers. In each pair, place the first triple at the anchor.
HISTORIES = (
    ((1, 7, 12, 4, 5, 6, 18), (3, 5, 6, 1, 2, 4, 7)),
    ((3, 4, 13, 1, 8, 10, 14), (2, 5, 7, 1, 3, 4, 6)),
)


def place(values, anchor):
    if anchor not in PLANS or anchor.count("1") != 3 or len(values) != 7:
        raise ValueError("Need a permutation of three active and four inactive stream identities")
    src = {"1": iter(values[:3]), "0": iter(values[3:])}
    return tuple(next(src[bit]) for bit in anchor)


def grid(amounts, volumes):
    if sum(amounts) != 53 or sum(volumes) != 2*CENTER:
        raise ValueError("Changed reference totals")
    values = {}
    for p in PLANS:
        result = release(amounts, p), release(volumes, p)
        check = tuple(sum(x for x, bit in zip(column, p) if bit == "1") for column in (amounts, volumes))
        if result != check:
            raise ValueError("Event computation disagrees with independent column sums")
        values[p] = result
    for p, (a, v) in values.items():
        if values[invert(p)] != (53-a, 28-v):
            raise ValueError("Invalid complement")
    return values


def eligible(values, target, tolerance):
    if type(tolerance) is not int or tolerance not in range(1, 5):
        raise ValueError("Use a registered tolerance")
    return sorted(p for p, (amount, volume) in values.items()
                  if amount == target and abs(volume-CENTER) <= tolerance)


def history():
    out = []
    for name, plan in ANCHORS.items():
        for episode, (a, v) in enumerate(HISTORIES):
            amounts, volumes = place(a, plan), place(v, plan)
            old = grid(amounts, volumes)
            if (old[plan] != (20, CENTER) or eligible(old, 20, 4) != [plan]
                    or eligible(old, 33, 4) != [invert(plan)]):
                raise ValueError("A history does not identify an old plan")
            out.append(dict(anchor=name, episode=episode+1, amounts=amounts, volumes=volumes,
                            plan=plan, mirror=invert(plan)))
    return out


def describe(winners, origin):
    if not winners:
        raise ValueError("Unreachable goal")
    costs = distances(winners)
    if len(costs) != len(PLANS):
        raise ValueError("Incomplete edit graph")
    for p in PLANS:
        if costs[p] != min(sum(a != b for a, b in zip(p, w)) for w in winners):
            raise ValueError("Graph distance and minimum edit disagree")
    near = sorted(set(neighbors(origin)) & set(winners))
    return dict(previous=origin, accepted=origin in winners, distance=costs[origin],
                one_edit=near, repairs=len(near),
                one_edit_share_among_winners=str(Fraction(len(near), len(winners))))


def cells(name):
    values = grid(AMOUNTS, VOLUMES[name])
    which = ("A",) if name == "width" else ("A", "B")
    levels = range(1, 5) if name == "width" else (3, 4)
    sequence, last = [], {}
    for k in levels:
        for mirrored in (False, True):
            for changed in (False, True):
                key = mirrored, changed
                original = 22 if changed else 20
                target = 53-original if mirrored else original
                winners = eligible(values, target, k)
                positive = eligible(values, original, k)
                if len(winners) != k or set(winners) != {invert(p) if mirrored else p for p in positive}:
                    raise ValueError("Solution count or reflection changed")
                if key in last and not last[key] < set(winners):
                    raise ValueError("Expected nested solutions")
                last[key] = set(winners)
                details = {}
                for who in which:
                    a = ANCHORS[who]
                    origin = invert(a) if mirrored else a
                    d = describe(winners, origin)
                    expected_repairs = (1 if who == "A" else 2) if changed else 0
                    if (values[origin] != (33 if mirrored else 20, CENTER)
                            or d["distance"] != int(changed) or d["repairs"] != expected_repairs):
                        raise ValueError("Changed old aggregate, distance, or local repairs")
                    details[who] = d
                sequence.append(dict(target=target, tolerance=k, changed=changed, mirrored=mirrored,
                                     solutions=winners, k=len(winners), anchors=details))
    return sequence


def control():
    histories = history()
    width = cells("width")
    repairs = cells("repairs")
    return dict(model_calls=0, type="environment_only", streams=7, plans=len(PLANS),
                amounts=AMOUNTS, volumes=VOLUMES, center=CENTER, histories=histories,
                width=width, repairs=repairs, heldout_checks=len(PLANS)*(len(width)+len(repairs)),
                materialized_plan_pairs=len(PLANS)*(len(histories)+len(VOLUMES)))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, control())
