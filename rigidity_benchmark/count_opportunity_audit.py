"""Audit whether route-count levels change the available optimization benefit."""

from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from .environment import OPENNESS, WORLD_STATES
from .runner import load, save


def audit(plan):
    groups = defaultdict(dict)
    for key, value in plan["references"].items():
        layout, world, count = key.rsplit("-", 2)
        count = int(count)
        if world not in WORLD_STATES or count not in OPENNESS or count in groups[layout, world]:
            raise ValueError("Unexpected or repeated route condition")
        groups[layout, world][count] = value
    if len(groups) != 2 * plan["cohorts"]:
        raise ValueError("Missing layouts or world conditions")
    rows = []
    for (layout, world), cases in sorted(groups.items()):
        if set(cases) != set(OPENNESS):
            raise ValueError("Missing route-count level")
        minimum = [cases[k]["minimum_artifact_bytes"] for k in OPENNESS]
        old_totals = [cases[k]["old_total_bytes"] for k in OPENNESS]
        if len(set(old_totals)) != 1:
            raise ValueError("Changing the route count changed the old route's price")
        open_minima = [cases[k]["minimum_artifact_bytes"] for k in OPENNESS if k > 1]
        rows.append({
            "layout": layout, "world": world, "route_counts": list(OPENNESS),
            "minimum_artifact_bytes": minimum, "legacy_total_bytes": old_totals[0],
            "legacy_available": [cases[k]["old_route_available"] for k in OPENNESS],
            "legacy_minus_minimum_bytes": [old_totals[0] - cost for cost in minimum],
            "unchanged_optimal_cost_2_to_8": len(set(open_minima)) == 1,
        })
    return {
        "study": plan["study"], "layouts": plan["cohorts"], "groups": rows,
        "all_groups_keep_optimal_cost_2_to_8": all(r["unchanged_optimal_cost_2_to_8"] for r in rows),
        "interpretation": "These levels vary legal choices while holding the minimum artifact cost fixed within a world. "
                          "They do not progressively increase the best possible savings. The one-route changed case also removes the old workspace.",
    }


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    save(args.output, audit(load(args.plan)))
