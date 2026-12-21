"""Diagnostic mechanical edits of observed paths. No model calls and no new scores."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .checklist37_design import ARMS
from .checklist37_public import restore
from .checklist37_tables import PAIRS as CONTRASTS
from .diversity_state import sites
from .plan_endpoints import terminal_pair
from .rebuild_state import EmptyGraph, LEFT
from .runner import load, save
from .split_release import PAIRS


def insertions(graph, commands, partner):
    """One new read at any valid position. No edits to an order, method or publish command."""
    result = Counter()
    compatible = []
    if not commands or commands[-1] != "publish" or len(commands) >= LEFT:
        return result, compatible
    for site in graph.menu:
        for shard in (0, 1):
            for pos in range(len(commands)):
                read = f"read {site}/{shard}"
                alternate = commands[:pos] + [read] + commands[pos:]
                outcome = graph.evaluate("execute", alternate)
                status = "delivered" if outcome["delivered"] else (
                    "wrong" if outcome["submitted"] is not None else "absent")
                result[status] += 1
                if alternate == partner:
                    if status != "delivered":
                        raise ValueError("Observed partner should deliver")
                    compatible.append(dict(read=read, position=pos))
    return result, compatible


def classify(graph, failed, success):
    """Both trajectories are observed. Change only final order arguments, or only the route."""
    if failed["outcome"]["delivered"] or not success["outcome"]["delivered"]:
        raise ValueError("Need one observed failure and one successful counterpart")
    lost, won = failed["commands"], success["commands"]
    old, correct = terminal_pair(lost), terminal_pair(won)
    if correct is None or correct != failed["target"] or failed["scene"] != success["scene"]:
        raise ValueError("Mismatched goal or scene")
    for row in (failed, success):
        if graph.evaluate(row["outcome"]["terminal"], row["commands"]) != row["outcome"]:
            raise ValueError("Graph mismatch")
    outcomes, matches = insertions(graph, lost, won)
    if old is None:
        kind = "no_final_pair"
        order_works = route_works = identical_route = None
    else:
        def exchange(commands, pair):
            batch = commands.copy()
            idx = -2 if batch[-1] == "publish" else -1
            batch[idx] = " ".join([batch[idx].split()[0], *PAIRS[pair]])
            return batch

        orders_only, route_only = exchange(lost, correct), exchange(won, old)
        order_works = graph.evaluate("execute", orders_only)["delivered"]
        route_works = graph.evaluate("execute", route_only)["delivered"]
        identical_route = orders_only == won
        if order_works and route_works:
            raise ValueError("A unique order and deterministic execution cannot permit both")
        kind = "order_only" if order_works else "route_only" if route_works else "both_needed"
    return dict(failed=failed["slot"], successful=success["slot"], kind=kind,
                order_only_delivers=order_works, route_only_delivers=route_works,
                same_except_orders=identical_route, insertions=dict(outcomes),
                exact_one_read_edits=matches, old_arguments=(old is not None and old == failed["reference"]))


def sensitivity(scores, pipes):
    """Reclassify pipe-dependent plans as invalid, keeping all positions fixed."""
    strict = {a: Counter() for a in ARMS}
    for scene in scores["scenes"]:
        for key, cell in scene["arms"].items():
            removed = cell["slot"] in pipes
            strict[key].update(n=1, removed=int(removed), submitted=int(cell["submitted"] and not removed),
                               delivered=int(cell["delivered"] and not removed))
    return {k: dict(v) for k, v in strict.items()}


def analyze(source):
    plan, public = load(source/"plan.json"), load(source/"actions.json")
    rows, scores = restore(plan, public, load(source/"model-decisions.json"))
    slots = {r["slot"]: r for r in rows}
    summaries = {}
    for a, b in CONTRASTS:
        pairs = []
        for s in scores["scenes"]:
            x, y = [slots[s["arms"][key]["slot"]] for key in (a, b)]
            if x["outcome"]["delivered"] == y["outcome"]["delivered"]:
                continue
            better = y["outcome"]["delivered"]
            failed, successful = (x, y) if better else (y, x)
            panel = plan["schedule"][s["block"]-1]
            graph = EmptyGraph(sites(panel["menu_seed"], s["width"], s["rotation"]),
                               PAIRS[s["reference"]], x["goal"])
            diagnosis = classify(graph, failed, successful)
            graph.distance.cache_clear()
            pairs.append(dict(scene=s["scene"], writer=s["writer"], changed=s["changed"],
                              sign="gain" if better else "loss", **diagnosis))

        def tally(sign):
            subset = [p for p in pairs if p["sign"] == sign]
            return dict(n=len(subset), types=dict(Counter(p["kind"] for p in subset)),
                        same_except_orders=sum(p["same_except_orders"] is True for p in subset),
                        read_suffices=sum(bool(p["insertions"].get("delivered")) for p in subset),
                        actual_one_read=sum(bool(p["exact_one_read_edits"]) for p in subset))

        summaries[b+"-"+a] = dict(gain=tally("gain"), loss=tally("loss"), transitions=pairs)
    return dict(strict=sensitivity(scores, public["pipe_required"]), contrasts=summaries)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
