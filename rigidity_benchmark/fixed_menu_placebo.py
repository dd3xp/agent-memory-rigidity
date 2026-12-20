"""Zero-call placebo on all eligible public v23 four-entry paths.

A relabeled method is applied to the same workspace, inputs and order pair.
Literal replay instead leaves incompatible method names in place. Neither
calculation predicts the decisions an agent would make under the other menu.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.build_reuse import digest
from .fixed_menu_control import layouts
from .fixed_menu_paths import translate
from .incumbent_control import equal_menu
from .rebuild_public import restore
from .rebuild_state import EmptyGraph
from .runner import load, save
from .selective_graph import EMPTY, METHODS


def remap(source, target, commands):
    if commands is None:
        return None
    current, result = EMPTY, []
    for i, cmd in enumerate(commands):
        result.append(translate(current, cmd, source.menu, target.menu))
        old = source.step(current, cmd)
        if old != target.step(current, result[-1]):
            raise ValueError("Label substitution did not preserve the edge")
        status, _, current = old
        if status in ("published", "rejected"):
            result.extend(commands[i+1:])
            break
    return result


def comparable(outcome):
    path = [{k: v for k, v in step.items() if k != "action"} for step in outcome["path"]]
    return dict(outcome, path=path)


def placebo(graph, row, labels):
    sites = sorted(graph.menu, key=lambda k: (graph.menu[k][0] != METHODS[0], k))
    if len(sites) != 4 or labels[0] != METHODS[0]:
        raise ValueError("Expected fixed first method and four entries")
    menu = {site: (name, *graph.menu[site][1:]) for site, name in zip(sites, labels, strict=True)}
    target = EmptyGraph(menu, graph.orders, row["goal"])
    terminal, actions = row["outcome"]["terminal"], row["commands"]
    new = remap(graph, target, actions)
    mapped = target.evaluate(terminal, new)
    raw = target.evaluate(terminal, actions)
    target.distance.cache_clear()
    old = row["outcome"]
    if comparable(old) != comparable(mapped) or remap(target, graph, new) != actions:
        raise ValueError("Path relabeling failed to invert")
    return dict(n=1, renamed=int(actions != new), delivered=int(old["delivered"]),
                mapped_delivered=int(mapped["delivered"]), literal_delivered=int(raw["delivered"]),
                literal_loss=int(old["delivered"] and not raw["delivered"]),
                literal_gain=int(raw["delivered"] and not old["delivered"]),
                literal_product_change=int(old["submitted"] != raw["submitted"]),
                actual_work=old["work"], mapped_work=mapped["work"], literal_work=raw["work"])


def check(source):
    inputs = ("plan.json", "actions.json", "model-decisions.json")
    plan, actions, ledger = [load(source/n) for n in inputs]
    rows, _, _ = restore(plan, actions, ledger)
    groups = {g["name"]: g for g in plan["schedule"]}
    results, owners = defaultdict(Counter), set()
    for row in rows:
        group = groups[row["group"]]
        if group["width"] != 4:
            continue
        owners.add(group["owner"])
        person = plan["acquisition"][group["owner"]-1]
        origin = EmptyGraph(equal_menu(person["menu_seed"], group), person["lesson"]["orders"], row["goal"])
        for width, rotation, kinds in layouts():
            results[width, rotation].update(placebo(origin, row, kinds))
        origin.distance.cache_clear()
    if len(results) != 10 or any(d["n"] != len(owners)*9 for d in results.values()):
        raise ValueError("Need ten relabelings per complete four-entry trace")
    return dict(offline=True, model_calls=0, study=plan["study"], histories=len(owners),
                input_sha256={n: digest((source/n).read_bytes()) for n in inputs},
                layouts=[dict(width=w, rotation=r, **d) for (w, r), d in sorted(results.items())])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
