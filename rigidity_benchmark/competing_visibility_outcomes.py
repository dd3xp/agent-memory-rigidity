"""Prospective display interaction for the competing failed order. No fitted data."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .conflict30_measures import signed
from .receipt_conflict_control import OUTCOMES
from .receipt_visibility_control import ARMS
from .runner import save

# "opposite" = J, the stale author's order. "repeat" = I, the distinct failed order.
J = "opposite"


def excess(block):
    """Signed excess J submissions in a single three-decision display block."""
    if (not isinstance(block, dict) or set(block) != set(ARMS)
            or any(item not in OUTCOMES for item in block.values())):
        raise ValueError("Expected all three resolved product outcomes")
    return int(block["stale"] == J) - int(block["off"] == J)


def profile(blocks):
    """Each pair is one directed world (shown, withheld). Never drop non-deliveries."""
    arm_counts = {arm: Counter() for arm in ARMS}
    shifts, effects = [], Counter()
    routes = Counter()
    for pair in blocks:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("Need both display bundles")
        shown, hidden = pair
        shifts.append(excess(hidden) - excess(shown))
        for name, block in (("shown", shown), ("withheld", hidden)):
            baseline, stale = block["off"], block["stale"]
            for arm in ARMS:
                arm_counts[arm][name, block[arm]] += 1
            effects[name, "lost"] += baseline == "target" and stale != "target"
            effects[name, "lost_to_J"] += baseline == "target" and stale == J
            effects[name, "rescued"] += baseline != "target" and stale == "target"
        routes[shown["stale"], hidden["stale"]] += 1
    primary = signed(shifts)
    primary["mean"] = sum(shifts)/len(shifts) if shifts else None
    primary["histogram"] = {str(k): shifts.count(k) for k in range(-2, 3)}
    displays = {}
    for name in ("shown", "withheld"):
        displays[name] = dict(
            routes={arm: {k: arm_counts[arm][name, k] for k in OUTCOMES} for arm in ARMS},
            excess_J=arm_counts["stale"][name, J] - arm_counts["off"][name, J],
            **{k: effects[name, k] for k in ("lost", "lost_to_J", "rescued")})
    return dict(primary=primary, displays=displays,
                stale_transitions={s: {h: routes[s, h] for h in OUTCOMES} for s in OUTCOMES})


def examples():
    """Distinguish displacement, delivery, no-note drift and a generic display effect."""
    def block(off, stale):
        return dict(off=off, current="target", stale=stale)

    good = block("target", "target")
    i = block("target", "repeat")
    j = block("target", J)
    both_j = block(J, J)
    cases = {
        "repair_only": (i, good),
        "swapped_errors": (i, j),
        "effect_from_control_only": (both_j, j),
        "delivery_lost": (good, j),
        "nonspecific_shift": (block("repeat", "repeat"), both_j),
        "two_unit_change": (block(J, "target"), j),
    }
    return dict(model_calls=0, synthetic=True, outcome="rebuild J and publish",
                order=["shown", "withheld"], base_pairs=24, changed_pairs=8,
                scenarios={name: profile([(good, good)]*24 + [pair]*8)
                           for name, pair in cases.items()})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, examples())
