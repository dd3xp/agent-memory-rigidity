"""Post hoc bounds on how much an unfinished one-shot command list can explain.

Only add a suffix before execution. The agent receives no feedback or new turn.
Published products, rejections and the observed endpoints are immutable.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .crossed_design import VIEWS
from .crossed_public import restore
from .diversity_state import environment, sites
from .rebuild_state import LEFT, EmptyGraph, measure, products
from .runner import load, save
from .selective_graph import EMPTY
from .split_release import PAIRS, build


def complete(graph, target, commands, observed):
    """Find an attaining minimum-work suffix in the uniform-price four-site task."""
    if graph.evaluate(observed["terminal"], commands) != observed:
        raise ValueError("Observed path changed")
    if observed["submitted"] is not None:
        return dict(status="accepted" if observed["delivered"] else "wrong")
    if not commands:
        return dict(status="no_batch")
    path = observed["path"]
    if path[-1]["status"] == "rejected":
        return dict(status="stopped")
    if len(path) != len(commands):
        raise ValueError("Unexecuted commands in a live prefix")
    remaining = path[-1]["remaining"]
    site, bits, product = EMPTY
    for cmd in commands:
        _, _, (site, bits, product) = graph.step((site, bits, product), cmd)
    tail = []
    if product != graph.goal:
        if site is None:
            site = min(graph.menu)
        for bit in (0, 1):
            if not bits & (1 << bit):
                tail.append(f"read {site}/{bit}")
        tail.append(" ".join((graph.menu[site][0], *target)))
    tail.append("publish")
    if len(commands) + len(tail) > LEFT:
        if remaining is not None:
            raise ValueError("Proposed completion misses an available path")
        return dict(status="out_of_steps")
    result = graph.evaluate("execute", commands + tail)
    extra = result["work"] - observed["work"]
    if (not result["delivered"] or result["path"][:len(path)] != path
            or len(result["path"]) != len(commands)+len(tail) or extra != remaining):
        raise ValueError("Suffix violates a prefix, cost bound or verdict")
    return dict(status="extendable", suffix=tail, more_work=extra, total_after_catalog=result["work"])


def summarize(groups):
    """The lower limit keeps recorded deliveries. The upper adds all possible completions."""
    stats = {}
    for arm in VIEWS:
        rows = groups[arm]
        counts = Counter(t["status"] for t in rows)
        lower = counts["accepted"]
        stats[arm] = dict(counts=dict(counts), observed=lower, prefix_upper=lower+counts["extendable"],
                          any_unsubmitted_upper=len(rows)-counts["wrong"],
                          extra_work=sum(t.get("more_work", 0) for t in rows))
    if len(set(map(len, groups.values()))) != 1:
        raise ValueError("Each scene needs all three assignments")
    bounds = {}
    baseline = stats["none"]
    for arm in ("matched", "stale"):
        bounds[arm] = {k: [stats[arm]["observed"]-baseline[k], stats[arm][k]-baseline["observed"]]
                       for k in ("prefix_upper", "any_unsubmitted_upper")}
    return dict(arms=stats, difference_from_none=bounds)


def check(source):
    plan = load(source/"plan.json")
    rows, _, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    by_name = {g["name"]: g for g in plan["schedule"]}
    outcomes, groups = {}, defaultdict(list)
    with TemporaryDirectory() as td:
        for row in rows:
            group = by_name[row["group"]]
            old, target = PAIRS[row["stale"]], PAIRS[row["target"]]
            args = group["menu_seed"], row["width"], row["rotation"]
            graph = EmptyGraph(sites(*args), old, row["goal"])
            observed, commands = row["outcome"], row["commands"]
            entry = complete(graph, target, commands, observed)
            if entry["status"] == "extendable":
                path = Path(td)/row["slot"]
                ref = build(path/"base", group["heldout"], args[0], "distinct", 4, target)
                task = environment(path/"real", ref, target, *args)
                other, = [k for k, v in graph.menu.items() if v[2] == "alternative"]
                trial = commands + entry["suffix"]
                physical = measure(task, old, other, "execute", trial, products(task, old))
                if physical != graph.evaluate("execute", trial):
                    raise ValueError("A proposed extension did not work on the actual files")
            graph.distance.cache_clear()
            groups[row["arm"]].append(entry)
            outcomes[row["slot"]] = dict(arm=row["arm"], **entry)
    if len(outcomes) != len(rows):
        raise ValueError("Slot collision")
    return dict(post_hoc=True, model_calls=0, slots=outcomes, **summarize(groups))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
