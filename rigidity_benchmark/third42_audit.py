"""Offline counterparts for the observed v42 recipes. Descriptive only, no additional tests of effect."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .diversity_state import LABELS, sites
from .fixed_menu_control import panel
from .runner import load, save
from .split_efficiency import _work
from .split_release import PAIRS, build
from .third_view import RECIPES, competitors, execute_release, inspect_goal, product_hash
from .third42_measures import label
from .third42_public import restore
from .third42_score import GOALS


def enumerate_paths(task, names, hashes, goal):
    paths = {}
    for site, first, recipe in product(names, (0, 1), RECIPES):
        lab = execute_release(task, dict(workspace=site, first=first, east=recipe[0], west=recipe[1]))
        statuses = [e["status"] for e in lab.trail]
        expected = "published" if recipe == goal else "rejected"
        if (statuses != ["catalog_inspected", "read", "read", "materialized", expected]
                or _work(lab) != 12288 or lab.catalog_bytes != 768 or lab.actions_used != 5
                or lab.published != (recipe == goal)
                or any(s["state"]["candidate_sha256"] != hashes[recipe] for s in lab.trail[-2:])):
            raise ValueError("Unexpected terminal product, path or work")
        paths[site, first, recipe] = (lab.published, hashes[recipe])
    if len(paths) != 72 or sum(v[0] for v in paths.values()) != 8:
        raise ValueError("Incomplete graph")
    return paths


def substitutions(paths, goal, d):
    """Compare all route changes and all one-field edits, starting with a rejected product."""
    site, first = d["workspace"], d["first"]
    chosen = d["east"], d["west"]
    route_only, one_edit = [], []
    for (w, i, pair), result in paths.items():
        if (site, first) != (w, i):
            if pair == chosen:
                route_only.append(result)
        elif sum(x != y for x, y in zip(chosen, pair)) == 1:
            one_edit.append(result)
    before = paths[site, first, chosen]
    after = paths[site, first, goal]
    fields = [s for s, x, y in zip(("east", "west"), chosen, goal) if x != y]
    if (before[0] or not after[0] or before[1] == after[1] or len(route_only) != 7
            or set(route_only) != {before} or len(one_edit) != 4
            or sum(x[0] for x in one_edit) != int(len(fields) == 1)):
        raise ValueError("Unverified route or operation substitution")
    return dict(wrong_fields=fields, plan_edits=len(fields), deliveries_after_route_change=0,
                deliveries_after_one_field_edit=int(len(fields) == 1), goal_pair_on_same_route=True)


def track(goal, by_arm):
    old = competitors(goal)
    chosen = {k: label(v) if v else None for k, v in by_arm.items()}
    # Same submitted product has the same coordinate under either assignment.
    def coordinate(pair):
        return int(pair == old["uniform"])-int(pair == old["mixed"])
    aligned = coordinate(by_arm["uniform"])-coordinate(by_arm["mixed"])
    delivered = {k: int(v == goal) for k, v in by_arm.items()}
    return dict(goal=label(goal), products=chosen, all_submitted=all(by_arm.values()),
                off_ok=bool(delivered["off"]), alignment=aligned,
                primary=delivered["off"]*(delivered["mixed"]-delivered["uniform"]))


def audit(plan, rows, eligible, root):
    checked, rejected, omitted, comparisons = 0, {}, [], []
    for g in plan["schedule"]:
        if g["owner"] not in eligible:
            continue
        folder, seed = root/g["name"], g["heldout"]
        base = build(folder/"base", seed, g["menu_seed"], "distinct", 4, PAIRS[0])
        hashes = {p: product_hash(seed, p) for p in RECIPES}
        if len(set(hashes.values())) != 9:
            raise ValueError("Ambiguous product")
        layouts = {}
        subset = [r for r in rows if r["group"] == g["name"]]
        for scene in sorted(set(r["scene"] for r in subset)):
            group = [r for r in subset if r["scene"] == scene]
            ref = group[0]
            w, rot = ref["width"], ref["rotation"]
            if w not in layouts:
                layouts[w] = panel(folder/str(w), base, LABELS[w, rot])
            goal = GOALS[ref["target"]]
            task = inspect_goal(layouts[w], goal, hashes)
            paths = enumerate_paths(task, sites(g["menu_seed"], w, rot), hashes, goal)
            checked += len(paths)
            by_arm = {}
            for row in group:
                choice, state = row["decision"], row["outcome"]
                by_arm[row["arm"]] = None
                if choice is None:
                    omitted.append(row["slot"])
                    continue
                pair = choice["east"], choice["west"]
                by_arm[row["arm"]] = pair
                observed = paths[choice["workspace"], choice["first"], pair]
                if observed != (state["delivered"], hashes[RECIPES[state["product"]]]):
                    raise ValueError("Recreated path and public product disagree")
                if not observed[0]:
                    rejected[row["slot"]] = substitutions(paths, goal, choice)
            if ref["changed"]:
                comparisons.append(dict(scene=scene, group=g["name"], width=w, **track(goal, by_arm)))
    aligned = [c for c in comparisons if c["all_submitted"]]
    ties = [c for c in aligned if c["primary"] == 0]
    def distribution(cells):
        counts = Counter(c["alignment"] for c in cells)
        return {str(x): counts[x] for x in range(-2, 3)}
    return dict(physical_programs=checked, model_calls=0, absent=omitted, repairs=rejected,
                changed=comparisons, complete=len(aligned), complete_alignment=distribution(aligned),
                complete_zero_contribution=distribution(ties))


def analyze(source):
    p = load(source/"plan.json")
    rows, stats, _ = restore(p, load(source/"actions.json"), load(source/"model-decisions.json"))
    with TemporaryDirectory() as tmp:
        result = audit(p, rows, stats["eligible"], Path(tmp))
    if (result["physical_programs"] != len(stats["cells"])*72
            or [c["primary"] for c in result["changed"]] !=
            [c["point"] for c in sorted(stats["cells"], key=lambda c: c["scene"]) if c["changed"]]):
        raise ValueError("Scene support or signed difference changed")
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
