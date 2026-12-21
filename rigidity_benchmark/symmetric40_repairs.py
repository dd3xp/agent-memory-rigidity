"""Verify observed file hashes, then vary only order arguments on the executed route."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .mirror_correction import stage
from .receipt_conflict_control import files, products
from .selective_graph import Graph
from .split_release import PAIRS
from .symmetric40_design import ARMS, world_of
from .symmetric_repair import _follow


def _witness(scene, bundle, record, row):
    base, layout, labels = bundle
    hashes = {idx: key for key, idx in labels.items()}
    task = stage(base, scene)
    graph = Graph(layout, PAIRS[scene.incumbent], "both")
    try:
        commands = record["commands"]
        actual, work = (None, 0) if commands is None else _follow(task, scene, labels, graph, commands)
        if actual != row["submitted"] or work != row["work"]:
            raise ValueError("Observed file or charge differs from the graph")
        info = dict(slot=row["slot"], route=row["route"], arm=row["arm"], submitted=actual,
                    actual_sha256=hashes.get(actual), goal_sha256=hashes[scene.target],
                    steps=row["executed"], workspace=row["last_site"], method=row["last_method"],
                    work=work, variants=[], arguments_changed=None)
        if actual is None or row["route"] in ("direct", "target"):
            return info

        # Post-terminal commands in a suggested batch were never executed.
        prefix = commands[:row["executed"]]
        if len(prefix) < 2 or prefix[-1] != "publish" or prefix[-2].split()[0] != row["last_method"]:
            raise ValueError("No live processing action to vary")
        method, *params = prefix[-2].split()
        changes = sum(x != y for x, y in zip(PAIRS[scene.target], params, strict=True))
        if changes != (2 if row["route"] == "repeat" else 1):
            raise ValueError("Unexpected argument distance")
        info["arguments_changed"] = changes
        for n, orders in enumerate(PAIRS):
            batch = prefix[:-2] + [" ".join((method, *orders)), "publish"]
            output, cost = _follow(task, scene, labels, graph, batch)
            if output != n or cost != work:
                raise ValueError("Parameter substitution affected the route or cost")
            info["variants"].append(dict(submitted=output, sha256=hashes[output], work=cost,
                                         delivered=output == scene.target))
        return info
    finally:
        graph.distance.cache_clear()


def verify(plan, rows, items):
    """Use real files without sending any request or editing a decision."""
    summary, witnesses = {a: Counter() for a in ARMS}, []
    with TemporaryDirectory() as temp:
        cache = {}
        for record, row in zip(rows, items, strict=True):
            if record["slot"] != row["slot"]:
                raise ValueError("Changed command order")
            scene = world_of(row["quartet"], record)
            key = record["scene"]
            if key not in cache:
                base, layout = files(Path(temp)/str(key), scene, record["heldout"], record["menu_seed"])
                cache[key] = base, layout, products(base, scene.target)
            info = _witness(scene, cache[key], record, row)
            witnesses.append(info)
            count = summary[row["arm"]]
            count["n"] += 1
            count[row["route"]] += 1
            if info["variants"]:
                count["repairable"] += 1
                count["repairable_work"] += row["work"]
                count["one_argument" if info["arguments_changed"] == 1 else "two_arguments"] += 1
    return dict(model_calls=0, interventions="last_argument_pair_only", summary=summary,
                witnesses=witnesses)
