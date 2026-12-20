"""Offline read-gate sensitivity for v34. Never substitute these for actual outcomes.

An unchanged batch can expose a possible recipe only after it passes file
preconditions. Run both read orders on every compatible site. Treat a disagreeing
or unavailable completion as unresolved. Keep the original denominator and work.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .common34_design import VIEWS
from .common34_public import restore
from .competing_score import score_item
from .diversity_state import environment, sites
from .rebuild_state import EmptyGraph, LEFT, measure, products
from .runner import load, save
from .selective_graph import METHODS
from .split_release import PAIRS, build

F, M, E, W = VIEWS


def simulate_prefix(task, graph, old, hashes, row):
    """Try no edits beyond two inserted input reads, with fixed negative controls."""
    commands = row["commands"]
    if not commands or commands[0].split()[0] not in METHODS:
        raise ValueError("Expected an immediate processing attempt")
    method = commands[0].split()[0]
    alternative, = (site for site, rule in graph.menu.items() if rule[2] == "alternative")

    def execute(batch):
        out = graph.evaluate("execute", batch)
        if measure(task, old, alternative, "execute", batch, hashes) != out:
            raise ValueError("The physical files and the state graph disagree")
        return out

    original = execute(commands)
    if (original != row["outcome"] or original["work"] or len(original["path"]) != 1
            or original["path"][0]["status"] != "rejected" or original["submitted"] is not None):
        raise ValueError("Actual processing did not stop before the files were read")
    mark = dict(slot=row["slot"], view=row["arm"], variants=[])
    if len(commands) + 2 > LEFT:
        return dict(**mark, state="budget")
    for name, (kind, price, _) in sorted(graph.menu.items()):
        if kind != method:
            continue
        for first in range(2):
            a, b = f"read {name}/{first}", f"read {name}/{1-first}"
            for prefix in ([a], [a, a], [a, b, "reset"]):
                failing = execute(prefix + commands[:1])
                if (failing["work"] != min(2, len(prefix))*price
                        or len(failing["path"]) != len(prefix) + 1
                        or failing["path"][-1]["status"] != "rejected"):
                    raise ValueError("Failed negative control")
            batch = [a, b] + commands
            out = execute(batch)
            if out["path"][2]["status"] != "materialized":
                raise ValueError("Complete inputs did not enable the requested method")
            case = score_item(dict(row, outcome=out, commands=batch))
            mark["variants"].append(dict(site=name, first=first, work=out["work"], product=case["product"]))
    outcomes = {(v["product"], v["work"]) for v in mark["variants"]}
    if len(outcomes) != 1:
        return dict(**mark, state="ambiguous" if outcomes else "no_site")
    product, work = outcomes.pop()
    return dict(**mark, state="fixed", product=product, work=work)


def tally(scenes, replace):
    """Hold out the shared reference or the workflow positions, or edit both."""
    counts = Counter()
    counts["scenes"] = len(scenes)
    deltas = {}
    for scene, cells in scenes.items():
        if set(cells) != set(VIEWS):
            raise ValueError("Missing view")
        result = {k: cells[k][int(k in replace)] for k in VIEWS}
        for k, r in result.items():
            counts[k] += int(r == "accepted")
        credit = result[F] == "accepted"
        value = 0
        for k, other in ((E, W), (W, E)):
            counts["changed"] += int(result[k] == "accepted")
            if credit:
                counts["own"] += int(result[k] == k)
                counts["other"] += int(result[k] == other)
                value += int(result[k] == k) - int(result[k] == other)
        deltas[str(scene)] = value
    keys = (*VIEWS, "changed", "scenes", "own", "other")
    return dict(**{k: counts[k] for k in keys}, net=sum(deltas.values()), deltas=deltas,
                informative=sum(bool(v) for v in deltas.values()))


def analyze(source):
    plan = load(source/"plan.json")
    rows, scored, _ = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    registry = {group["name"]: group for group in plan["schedule"]}
    panels = defaultdict(list)
    for r in rows:
        panels[r["scene"]].append(r)
    instances = {}
    cases = []
    for scene, positions in panels.items():
        instances[scene] = {}
        with TemporaryDirectory() as tmp:
            task = None
            for r in positions:
                label = score_item(r)["product"]
                arm = r["arm"]
                adjusted = label
                if r["commands"] and r["commands"][0].split()[0] in METHODS:
                    if task is None:
                        cfg = registry[r["group"]]
                        seed = cfg["menu_seed"]
                        old, target = PAIRS[r["reference"]], PAIRS[r["target"]]
                        setup = seed, r["width"], r["rotation"]
                        ref = build(Path(tmp)/"base", cfg["heldout"], seed, "distinct", 4, target)
                        task = environment(Path(tmp)/"files", ref, target, *setup)
                        graph = EmptyGraph(sites(*setup), old, r["goal"])
                        hashes = products(task, old)
                    result = simulate_prefix(task, graph, old, hashes, r)
                    cases.append(result)
                    if result["state"] == "fixed":
                        adjusted = result["product"]
                if arm in instances[scene]:
                    raise ValueError("Overwritten decision")
                instances[scene][arm] = label, adjusted
            if task is not None:
                graph.distance.cache_clear()
    table = {key: tally(instances, repl) for key, repl in
             (("observed", ()), ("reference_only", (F,)), ("workflow_only", (M, E, W)), ("all", VIEWS))}
    if table["observed"]["deltas"] != {str(s["scene"]): s["delta"] for s in scored["scenes"]}:
        raise ValueError("The original scores changed")
    variants = sum(len(v["variants"]) for v in cases)
    return dict(model_calls=0, observed_positions=len(rows), variants=variants, negative_controls=3*variants,
                immediate_rejections=len(cases), states=dict(Counter(v["state"] for v in cases)),
                tables=table, cases=cases)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
