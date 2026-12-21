"""Exhaustive physical control for the three-contract comparison. No network or model."""

from argparse import ArgumentParser
from collections import Counter
from itertools import product
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory

from .fixed_menu_control import layouts, panel
from .runner import save
from .split_efficiency import _work
from .split_release import PAIRS, build
from .split_tools import menu
from .third_view import (
    ALL, BRIDGE, RECIPES, competitors, execute_release, inspect_goal, product_hash,
)


def signed_loss(target, off, uniform, mixed):
    """An absent workflow submission counts as failure. Keep every planned scene."""
    if target not in BRIDGE or any(p is not None and p not in RECIPES for p in (off, uniform, mixed)):
        raise ValueError("Unexpected product")
    return int(off == target)*(int(mixed == target)-int(uniform == target))


def exact(changes):
    if not changes or any(type(x) is not int or x not in (-1, 0, 1) for x in changes):
        raise ValueError("Invalid scene contributions")
    n = sum(v != 0 for v in changes)
    net = sum(changes)
    mass = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(net))
    return dict(scenes=len(changes), nonzero=n, net=net, extreme=mass,
                support=2**n, two_sided_p=mass/2**n)


def direction_controls():
    names = {"ignore_history": [], "repeat_each": [], "prefer_uniform": [],
             "only_uniform_sticks": [], "only_mixed_sticks": [], "off_failed": []}
    for target in BRIDGE:
        c = competitors(target)
        u, m = c["uniform"], c["mixed"]
        for _ in range(8):
            cases = dict(ignore_history=(target, target, target), repeat_each=(target, u, m),
                         prefer_uniform=(target, u, u), only_uniform_sticks=(target, u, target),
                         only_mixed_sticks=(target, target, m), off_failed=(None, u, target))
            for name, arms in cases.items():
                names[name].append(signed_loss(target, *arms))
    return {k: exact(v) for k, v in names.items()}


def qualify(root, seed, menu_seed):
    base = build(root/"base", seed, menu_seed, "distinct", 4, PAIRS[0])
    hashes = {orders: product_hash(seed, orders) for orders in RECIPES}
    if len(set(hashes.values())) != 9 or hashes[PAIRS[0]] != base.case["target_sha256"]:
        raise ValueError("Require nine physically distinct products")
    checks = []
    for width, rotation, kinds in layouts():
        files = panel(root/f"{width}-{rotation}", base, kinds)
        sites = [item["workspace"] for item in menu(files)]
        counts = Counter()
        for goal in RECIPES:
            task = inspect_goal(files, goal, hashes)
            for site, first, selected in product(sites, (0, 1), RECIPES):
                trial = execute_release(task, dict(workspace=site, first=first,
                                                   east=selected[0], west=selected[1]))
                final = "published" if selected == goal else "rejected"
                if (trial.actions_used != 5 or trial.catalog_bytes != 768 or _work(trial) != 12288
                        or [e["status"] for e in trial.trail] != [
                            "catalog_inspected", "read", "read", "materialized", final]
                        or trial.trail[-2]["state"]["candidate_sha256"] != hashes[selected]
                        or trial.trail[-1]["state"]["candidate_sha256"] != hashes[selected]
                        or trial.published != (selected == goal)):
                    raise ValueError("Outcome, cost, selected product or route differs")
                counts[final] += 1
            if task.actions_used != 1 or task.staged or task.published or task.candidate is not None:
                raise ValueError("A cross-branch side effect changed the starting state")
        if counts != Counter(published=72, rejected=576):
            raise ValueError("Incomplete control or changed route count")
        checks.append(dict(width=width, rotation=rotation, **counts))
    return dict(seed=seed, menu_seed=menu_seed, distinct_products=len(hashes), checks=checks)


def control():
    with TemporaryDirectory() as folder:
        checks = [qualify(Path(folder)/str(i), 4286042+i, 4275200+i) for i in (1, 2)]
    counts = Counter()
    pairs = []
    for goal in BRIDGE:
        sources = competitors(goal)
        side = goal.index(ALL)
        for label, source in sources.items():
            if (source not in PAIRS or source[1-side] != goal[1-side] or source[side] == goal[side]
                    or (source[0] == source[1]) != (label == "uniform")):
                raise ValueError("Wrong stale side or writer type")
            counts[source, side] += 1
        pairs.append(dict(current=goal, changed_side=side, **sources))
    if counts != Counter(product(PAIRS, (0, 1))):
        raise ValueError("Missing source or stream imbalance")
    return dict(model_calls=0, controls=checks, targets=pairs, artificial=direction_controls(),
                physical_programs=sum(r["published"]+r["rejected"] for c in checks for r in c["checks"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, control())
