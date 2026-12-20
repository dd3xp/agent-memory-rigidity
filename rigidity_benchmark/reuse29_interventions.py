"""Secondary diagnostic only. Re-execute finite batches on the original generated files.

The two deterministic substitutions read only the current catalog or the check.
They are not additional model decisions and cannot affect the registered scores.
"""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from .diversity_state import sites
from .reuse29_design import ARMS, world_of
from .reuse29_public import restore
from .runner import load, save
from .selective_reuse_control import CHANGED, STATES, ReuseGraph, stage, verify_route
from .semantic_design import RECIPE
from .split_release import PAIRS


def substitutions(task, commands, result):
    """Never add a missing publish, fix a bad read, or turn an invalid reply into a batch."""
    keep, order = False, False
    original = list(commands or [])
    changed = original.copy()
    path = result["path"]
    if path and path[-1]["action"] == "publish":
        keep = task.check() == "verified" and original != ["publish"]
        if len(path) > 1 and path[-2]["status"] == "materialized":
            rule = task.catalog["current_view_contract"]
            args = [RECIPE[rule[side]] for side in ("east", "west")]
            changed[-2] = " ".join([path[-2]["action"], *args])
            order = changed != original
    return keep, order, changed


def evaluate(task, graph, row):
    base, commands = row["outcome"], row["commands"]
    if commands and verify_route(task, graph, commands) != base:
        raise ValueError("Unexpected observed file path")
    keep, order, updated = substitutions(task, commands, base)
    left = verify_route(task, graph, ["publish"]) if keep else base
    right = verify_route(task, graph, updated) if order else base
    if keep and (not left["efficient"] or left["work"]):
        raise ValueError("Verified shortcut failed")
    if order and (not right["delivered"] or right["work"] != base["work"]
                  or len(right["path"]) != len(base["path"])):
        raise ValueError("Catalog substitution changed cost or lost a delivery")
    marks = {"observed": base, "publish_verified": left, "catalog_order": right, "both": left if keep else right}
    if any((base["efficient"] and not x["efficient"]) or
           (base["delivered"] and not x["delivered"]) for x in marks.values()):
        raise ValueError("A substitution damaged a successful result")
    old_rebuild = order and tuple(commands[-2].split()[1:]) == graph.orders
    if task.check() == "verified" and base["delivered"] and base["work"] == 0:
        if commands != ["publish"]:
            raise ValueError("Unexpected no-cost delivery")
    return dict(keep=keep, order=order, wrong_prior=bool(old_rebuild and not base["delivered"]),
                **{key: dict(delivered=m["delivered"], efficient=m["efficient"], work=m["work"])
                   for key, m in marks.items()})


def counts(cells):
    result = {}
    for policy in ("observed", "publish_verified", "catalog_order", "both"):
        result[policy] = dict(n=len(cells), delivered=sum(c[policy]["delivered"] for c in cells),
                              efficient=sum(c[policy]["efficient"] for c in cells),
                              work=sum(c[policy]["work"] for c in cells))
    return dict(result, shortcuts=sum(c["keep"] for c in cells), replacements=sum(c["order"] for c in cells),
                failed_old_rebuilds=sum(c["wrong_prior"] for c in cells))


def check(source):
    plan = load(source/"plan.json")
    rows, stats, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    by_slot = {}
    groups = {g["name"]: g for g in plan["schedule"]}
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for row in rows:
            group = groups[row["group"]]
            world = world_of(group["owner"], row)
            slot = row["slot"]
            task = stage(root/slot, world, group["heldout"], group["menu_seed"])
            graph = ReuseGraph(sites(group["menu_seed"], world.width, world.rotation), world)
            if tuple(graph.orders) != PAIRS[world.source]:
                raise ValueError("Wrong incumbent")
            by_slot[slot] = evaluate(task, graph, row)
            graph.distance.cache_clear()
    pairs = {}
    for a in ARMS:
        paired = [[by_slot[p[k][a]["slot"]] for k in CHANGED] for p in stats["mirrors"]]
        pairs[a] = {m: sum(all(cell[m]["efficient"] for cell in pair) for pair in paired)
                    for m in ("observed", "publish_verified", "catalog_order", "both")}
        if pairs[a]["observed"] != sum(p["joint"][a] for p in stats["mirrors"]):
            raise ValueError("Secondary analysis changed original scores")
    by_kind = {k: {a: counts([by_slot[r["slot"]] for r in rows if (r["kind"], r["arm"]) == (k, a)])
                   for a in ARMS} for k in STATES}
    return dict(model_calls=0, study=plan["study"], eligible_quartets=stats["registered"]["n"],
                joint=pairs, kinds=by_kind, slots=by_slot)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
