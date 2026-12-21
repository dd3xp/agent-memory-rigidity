"""Compare two bounded uses of 128 slots on the public layout, without outcomes."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product, combinations
from math import comb
from pathlib import Path

from .bank35_design import check_plan
from .bank_exposure import sensitivity
from .bank_pairing import displayed, layouts
from .runner import load, save

WIDTHS = (1, 2, 3, 4)


def chance(n, active, aligned):
    """Independent informative scenes with common magnitude. Planning scenario only."""
    if n not in (16, 32) or not 0 <= active <= 1 or not 0 <= aligned <= 1:
        raise ValueError("Outside planning grid")
    return sum(comb(n, k)*active**k*(1-active)**(n-k)*sensitivity(k, aligned)
               for k in range(n+1))


def positions(plan):
    """All draws balance the east-stale example within panel, target and width."""
    acceptable = []
    halves = list(combinations(WIDTHS, 2))
    for choices in product(halves, repeat=4):
        # Choices identify the widths with east-stale shown first for each panel.
        if not all(sum(w in widths for widths in choices) == 2 for w in WIDTHS):
            continue
        width, goal, donor = Counter(), Counter(), Counter()
        for group, subset in zip(plan["schedule"], choices, strict=True):
            for w, t in product(WIDTHS, group["edge"]):
                first = t ^ (2 if w in subset else 1)
                second = t ^ (1 if w in subset else 2)
                if not any((first, second) in displayed(j) for j in range(4)):
                    raise ValueError("Invented display")
                width[w, first == (t ^ 2)] += 1
                goal[t, first == (t ^ 2)] += 1
                donor[first] += 1
        if set(width.values()) != {4} or set(goal.values()) != {4} or set(donor.values()) != {8}:
            raise ValueError("Unbalanced record position")
        acceptable.append([list(pair) for pair in choices])
    return acceptable


def report(plan):
    check_plan(plan)
    first = positions(plan)
    paired = layouts(plan)
    setups = [dict(banks=2, scenes=16, matched_joint=True, every_width_in_every_panel=False,
                   split_scene_swaps=16, balanced_templates=len(paired)),
              dict(banks=1, scenes=32, matched_joint=False, every_width_in_every_panel=True,
                   split_scene_swaps=32, balanced_templates=len(first))]
    for s in setups:
        s["decisions"] = s["banks"] * s["scenes"] * 4
        s["scenarios"] = [dict(nonzero=p, positive_given_nonzero=r,
                               chance=round(chance(s["split_scene_swaps"], p, r), 8))
                          for p, r in product((.125, .25, .375, .5), (.75, .9, 1))]
    return dict(model_calls=0, outcomes_used=0, sampled=False, candidates=setups,
                minimum_nonzero=next(k for k in range(33) if sensitivity(k, 1) > 0),
                balanced_split_templates=first)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, report(load(args.plan)))
