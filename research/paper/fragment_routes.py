"""File and graph witness for the opaque two-fragment diagnostic. No external calls."""

from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from rigidity_benchmark.diversity_state import environment, sites
from rigidity_benchmark.fixed_menu_control import layouts
from rigidity_benchmark.rebuild_state import EmptyGraph, measure, products
from rigidity_benchmark.selective_graph import EMPTY, METHODS
from rigidity_benchmark.split_control import edit_mask
from rigidity_benchmark.split_release import PAIRS, build

from .fragment_worlds import DESIGNS, MASKS, World, check, combine

DATA_SEED, MENU_SEED = 202612261, 202612263
FIELDS = {"artifacts", "bytes_per_artifact", "kind", "operation_work", "workspace"}


def menu_only(task):
    """A local front end. Neither a semantic catalog nor a review API reaches the policy."""
    entries = task.catalog["verified_workspaces"]
    check(len(entries) == 4 and all(set(m) == FIELDS for m in entries), "Unexpected menu")
    return canonical(entries)


def files(task):
    rows = []
    for site, group in task.families.items():
        for key, artifact in group.items():
            meta = artifact["file"]
            value = (task.root / meta["path"]).read_bytes()
            check(len(value) == meta["bytes"] == 5888 and digest(value) == meta["sha256"],
                  "Unexpected physical data")
            rows.append((site, key, meta["sha256"]))
    check(len(rows) == 8, "Two packets per site required")
    return tuple(rows)


def before_publish(graph):
    """Project only finite, single-decision prefix transitions, never scorer distances."""
    commands = (["reset"] + [f"read {n}/{i}" for n in graph.menu for i in (0, 1)]
                + [" ".join((m, *a)) for m, a in product(METHODS, PAIRS)])
    queue, seen, edges = [EMPTY], {EMPTY}, []
    for state in queue:
        for cmd in commands:
            status, cost, successor = graph.step(state, cmd)
            edges.append((state, cmd, status, cost, successor))
            if status != "rejected" and successor not in seen:
                queue.append(successor)
                seen.add(successor)
    return len(seen), tuple(edges)


def paths(menu):
    """All simple two-read submissions, including incorrect materializations."""
    for name, (method, _, _) in menu.items():
        for first, args in product((0, 1), PAIRS):
            yield args, [f"read {name}/{first}", f"read {name}/{1-first}",
                         " ".join((method, *args)), "publish"]


def paths_checked(task, graph, old, target):
    other, = (k for k, v in graph.menu.items() if v[2] == "alternative")
    hashes = products(task, old)
    count = published = 0
    for pair, commands in paths(graph.menu):
        result = graph.evaluate("execute", commands)
        physical = measure(task, old, other, "execute", commands, hashes)
        check(physical == result and len(result["path"]) == 4
              and result["delivered"] == (pair == target)
              and result["submitted"] == edit_mask(old, pair), "File or graph disagreement")
        check(result["work"] == result["minimum"] == 12288 and task.catalog_bytes == 768,
              "Changed work")
        count += 1
        published += result["delivered"]
    check(count == 32 and published == 8, "Missing physical option")
    return count, published


def visible_inputs(menus):
    """Use the actual projected menu for each target, grouping by all observer inputs."""
    inputs = defaultdict(set)
    design = next(d for d in DESIGNS if d.name == "balanced")
    for old, q, probe, target in product(range(4), repeat=4):
        w = World(old, q, probe, target)
        check(combine(q, w.cards(3)) == target, "Failed reconstruction")
        for mask in MASKS.values():
            # Menus are equal at fixed layout even if a semantic target changes.
            key = mask, menus[target], canonical(design.view(w, mask))
            inputs[key].add(target)
    for (mask, _, _), targets in inputs.items():
        check(len(targets) == 4 >> mask.bit_count(), "Interface reveals a missing side")
    return len(inputs)


def layout(root, width, rotation):
    menu = sites(MENU_SEED, width, rotation)
    menus, inputs, prefixes = {}, set(), {}
    total = published = 0
    for t, target in enumerate(PAIRS):
        base = build(root / f"base{t}", DATA_SEED, MENU_SEED, "distinct", 4, target)
        task = environment(root / f"task{t}", base, target, MENU_SEED, width, rotation)
        menus[t] = menu_only(task)
        inputs.add(files(task))
        for old in PAIRS:
            graph = EmptyGraph(menu, old, edit_mask(old, target))
            try:
                size, edges = before_publish(graph)
                check(prefixes.setdefault(old, edges) == edges, "Target changed a prefix")
                n, hits = paths_checked(task, graph, old, target)
                total += n
                published += hits
            finally:
                graph.distance.cache_clear()
    check(len(set(menus.values())) == len(inputs) == 1, "Target leaked via menu or packets")
    return dict(methods=width, rotation=rotation, workspaces=len(menu),
                menus=len(set(menus.values())), packet_sets=len(inputs),
                states=size, prefix_edges=len(edges), observer_inputs=visible_inputs(menus),
                submissions=total, correct=published, work_each=13056)


def routes():
    rows = []
    for width, rotation, _ in layouts():
        with TemporaryDirectory() as tmp:
            rows.append(layout(Path(tmp), width, rotation))
    return rows
