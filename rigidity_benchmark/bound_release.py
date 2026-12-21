"""Offline qualification of a four-field choice over the cheapest release routes.

This interface has no target, note, assignment, prior answer or credential.
It completes the mechanics of reading and publication. A missing choice is
never inferred from the other fields.
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from .diversity_state import LABELS, sites
from .rebuild_state import EmptyGraph, LEFT
from .runner import save
from .selective_graph import EDITS, METHODS
from .split_control import edit_mask
from .split_release import PAIRS


def compile_choice(menu, choice):
    if type(choice) is not dict or set(choice) != {"workspace", "first", "east", "west"}:
        raise ValueError("Require four explicit choices")
    name = choice["workspace"]
    if type(name) is not str or name not in menu:
        raise ValueError("Unknown workspace")
    first = choice["first"]
    orders = choice["east"], choice["west"]
    if type(first) is not int or first not in (0, 1) or orders not in PAIRS:
        raise ValueError("Invalid input order or processing choice")
    method = menu[name][0]
    if method not in METHODS:
        raise ValueError("Invalid menu")
    return [f"read {name}/{first}", f"read {name}/{1-first}",
            " ".join((method, *orders)), "publish"]


def closed_choices(menu):
    options = {}
    for site, first, index in product(menu, (0, 1), range(4)):
        a, b = PAIRS[index]
        batch = compile_choice(menu, dict(workspace=site, first=first, east=a, west=b))
        options[site, first, index] = batch
    if len(options) != 32 or len({tuple(c) for c in options.values()}) != 32:
        raise ValueError("Duplicate or absent plans")
    return options


def qualify_menu(menu):
    choices = closed_choices(menu)
    counts = Counter()
    for origin, target in product(PAIRS, repeat=2):
        graph = EmptyGraph(menu, origin, edit_mask(origin, target))
        winners = set()
        for (name, first, idx), batch in choices.items():
            result = graph.evaluate("execute", batch)
            correct = PAIRS[idx] == target
            if (result["submitted"] != edit_mask(origin, PAIRS[idx])
                    or result["submitted"] not in EDITS or result["delivered"] != correct
                    or result["minimum"] != 12288 or result["work"] != result["minimum"]
                    or len(result["path"]) != 4):
                raise ValueError("Compiler changed a product, cost or path")
            counts["submitted"] += 1
            if correct:
                winners.add((name, first))
                counts["delivered"] += 1
        if winners != set(product(menu, (0, 1))):
            raise ValueError("Lost a minimum-work route")
    return dict(counts)


def score(goal, reference, west_wrong, east_wrong):
    """Count directed losses only where the preassigned no-note position delivered."""
    if (type(goal) is not int or goal not in range(4)
            or any(x is not None and (type(x) is not int or x not in range(4))
                   for x in (reference, west_wrong, east_wrong))):
        raise ValueError("Unknown order")
    a, b = goal ^ 1, goal ^ 2

    def direction(x):
        return int(x == a) - int(x == b)
    return int(reference == goal) * (direction(west_wrong) - direction(east_wrong))


def physical_qualification(root):
    """Cross the same two physical input files with every target and menu."""
    from .diversity_state import environment
    from .rebuild_state import products
    from .route_breadth import fork
    from .split_efficiency import _work
    from .split_learning import _inputs
    from .split_release import build
    from .split_tools import FINAL, answer_for

    seed, menu_seed = 27151815, 27156890
    baseline = None
    targets = set()
    counts = Counter()
    for idx, goal in enumerate(PAIRS):
        folder = root/str(idx)
        base = build(folder/"reference", seed, menu_seed, "distinct", 4, goal)
        for width, rotation in sorted(LABELS):
            task = environment(folder/f"{width}-{rotation}", base, goal, menu_seed, width, rotation)
            hashes = products(task, PAIRS[0])
            stamp = (_inputs(task), hashes)
            if baseline is None:
                baseline = stamp
            if stamp != baseline:
                raise ValueError("The same inputs must yield the same four product hashes")
            targets.add(task.case["target_sha256"])
            for (_, _, choice), batch in closed_choices(sites(menu_seed, width, rotation)).items():
                lab = fork(task)
                commands = answer_for(FINAL, "execute", {"actions": batch}, LEFT)["actions"]
                before = _work(lab)
                events = lab.apply(commands)
                correct = choice == idx
                status = "published" if correct else "rejected"
                if ([event["status"] for event in events] != ["read", "read", "materialized", status]
                        or _work(lab)-before != 12288
                        or hashes[events[2]["state"]["candidate_sha256"]] != edit_mask(PAIRS[0], PAIRS[choice])
                        or events[2]["state"]["candidate_sha256"] != events[3]["state"]["candidate_sha256"]):
                    raise ValueError("Physical submission differs from the state graph")
                counts[status] += 1
    if len(targets) != 4 or len(set(baseline[0])) != 2:
        raise ValueError("Invalid file exercise")
    return dict(seed=seed, menu_seed=menu_seed, shared_inputs=list(baseline[0]),
                targets=sorted(targets), **counts)


def qualification():
    tables = []
    for width, turn in sorted(LABELS):
        menu = sites(27156890, width, turn)  # public v27 menu for offline examples only
        if len({m[0] for m in menu.values()}) != width:
            raise ValueError("Method count drift")
        tables.append(dict(width=width, rotation=turn, **qualify_menu(menu)))
    checked = 0
    for goal, ref, a, b in product(range(4), *([None, 0, 1, 2, 3],)*3):
        value = score(goal, ref, a, b)
        if (value != -score(goal, ref, b, a) or abs(value) > 2
                or (a == b or ref != goal) and value):
            raise ValueError("A default or failed reference can score")
        checked += 1
    with TemporaryDirectory() as scratch:
        files = physical_qualification(Path(scratch))
    return dict(physical=files, offline=True, synthetic_only=True, model_calls=0, menu_seed=27156890,
                distinct_layouts=len(tables), reference_target_pairs_per_layout=16,
                choices_per_graph=32, delivered_per_graph=8, work_per_choice=12288,
                graph_paths=sum(t["submitted"] for t in tables),
                delivered_paths=sum(t["delivered"] for t in tables),
                directional_outcome_tables=checked, layouts=tables)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    save(parser.parse_args().output, qualification())
