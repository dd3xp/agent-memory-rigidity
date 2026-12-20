"""What is identifiable if a log hides only the last rebuilt order?

The coarsened view retains success, the full executed prefix, workspaces,
method, edge prices, remaining distance, action statuses and whether the
last two instructions agree. The reader knows the task and old target.
No policy probabilities or independence across files are assumed.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import product
from pathlib import Path

from .diversity_state import sites
from .facts33_public import restore
from .paired_author_orders import classify
from .runner import load, save
from .selective_graph import Graph
from .split_control import edit_mask
from .split_release import PAIRS


def hidden(outcome, order):
    """Only the last materialized edge loses its parameter label."""
    view = deepcopy(outcome)
    edge, pub = view["path"][-2:]
    if (edge["status"] != "materialized" or pub["action"] != "publish"
            or pub["status"] not in ("published", "rejected")):
        raise ValueError("Expected a final computation followed by publication")
    del edge["edit"]
    return view, order in (0, 3)


def possibilities(row, score):
    """Enumerate all four parameter pairs on the same executed command path."""
    i, t = row["incumbent"], row["target"]
    j = i ^ 3
    if score["route"] in ("direct", "absent"):
        return []
    actions = row["commands"]
    if actions[-1] != "publish" or len(row["outcome"]["path"]) != len(actions):
        raise ValueError("Unexecuted suffix or missing publication")
    method, *args = actions[-2].split()
    real = PAIRS.index(tuple(args))
    wanted = hidden(row["outcome"], real)
    menu = sites(row["menu_seed"], row["width"], row["rotation"])
    graph = Graph(menu, PAIRS[i], edit_mask(PAIRS[i], PAIRS[t]))
    feasible = []
    for n, orders in enumerate(PAIRS):
        cmds = actions[:-2]+[" ".join((method, *orders)), "publish"]
        result = graph.evaluate("execute", cmds)
        if hidden(result, n) == wanted:
            feasible.append(n)
    graph.distance.cache_clear()
    expected = {i, j} if real in (i, j) else {real}
    if real != score["submitted"] or set(feasible) != expected:
        raise ValueError("Unexpected equivalence class")
    return feasible


def interval(pair_support):
    """Each entry contains the two sets of possible old-answer indicators."""
    values = {0}
    for left, right in pair_support:
        if any(not set(s) or not set(s) <= {0, 1} for s in (left, right)):
            raise ValueError("An unresolved choice is not a zero")
        values = {prior+b-a for prior in values for a, b in product(left, right)}
    if values != set(range(min(values), max(values)+1)):
        raise ValueError("Noncontiguous support")
    return [min(values), max(values)]


def bounds(rows, pairs):
    """This is an identified set for a redacted log, never a confidence interval."""
    by_id = {r["slot"]: r for r in rows}
    ambiguities, supports, loss, rescue = [], [], [], []
    full = 0
    for pair in pairs:
        if pair["arm"] != "stale":
            continue
        j = pair["incumbent"] ^ 3
        left, right = pair["facts"], pair["plus"]
        options = []
        for label, score in (("facts", left), ("plus", right)):
            r = by_id[score["slot"]]
            possible = possibilities(r, score)
            flags = sorted({int(n == j) for n in possible} or {0})
            if int(score["route"] == "opposite") not in flags:
                raise ValueError("Observed action outside the feasible set")
            if len(flags) == 2:
                ambiguities.append(dict(slot=r["slot"], pair=r["pair"], condition=label,
                                        possible=possible, observed=score["submitted"]))
            options.append(flags)
        supports.append(options)
        loss.append(([0], options[1] if left["delivered"] else [0]))
        rescue.append(([0], options[0] if right["delivered"] else [0]))
        full += int(right["route"] == "opposite")-int(left["route"] == "opposite")
    if len(supports) != 32:
        raise ValueError("Missing changed comparison")
    return dict(pairs=len(supports), observed_excess_j=full, feasible_excess_j=interval(supports),
                feasible_lost_to_j=interval(loss), feasible_rescued_from_j=interval(rescue),
                comparable_errors=dict(Counter(r["condition"] for r in ambiguities)), ambiguous=ambiguities)


def rebuilt(score):
    return None if score["route"] in ("absent", "direct") else score["submitted"]


def panel(rows):
    """Each writer has its own facts control under both goal directions."""
    goals = sorted({r["target"] for r in rows})
    actors = {r["target"]: r["writer"] for r in rows if r["arm"] == "current"}
    if len(rows) != 4 or len(goals) != 2 or len(set(actors.values())) != 2:
        raise ValueError("Missing matched writers")
    index = {(r["target"], r["writer"]): r for r in rows}
    grids, patterns = {}, {}
    for policy in ("facts", "plus"):
        matrix = [[rebuilt(index[t, actors[s]][policy]) for s in goals] for t in goals]
        grids[policy] = matrix
        patterns[policy] = classify(goals, matrix, [None, None])["pattern"]
    writers = []
    for col, old in enumerate(goals):
        fit, changed = index[old, actors[old]], index[goals[1-col], actors[old]]
        if (fit["arm"], changed["arm"], changed["incumbent"] ^ 3) != ("current", "stale", old):
            raise ValueError("Wrong old order or role")
        possible = not fit["facts"]["delivered"] and changed["facts"]["delivered"]
        dual = possible and fit["plus"]["delivered"] and not changed["plus"]["delivered"]
        fixed = {label: all(row[col] == old for row in grid) for label, grid in grids.items()}
        writers.append(dict(writer=actors[old], source=old, fit=fit["pair"], changed=changed["pair"],
                            opportunity=possible, dual=dual, specific=dual and fixed["plus"],
                            facts_fixed=fixed["facts"], plus_fixed=fixed["plus"]))
    return dict(scene=rows[0]["scene"], goals=goals, patterns=patterns, writers=writers, grids=grids)


def crossing(pairs):
    grouped = defaultdict(list)
    for p in pairs:
        grouped[p["scene"]].append(p)
    if set(grouped) != set(range(16)):
        raise ValueError("Missing files")
    panels = [panel(grouped[k]) for k in sorted(grouped)]
    authors = [w for f in panels for w in f["writers"]]
    fields = ("opportunity", "dual", "specific", "facts_fixed", "plus_fixed")

    def tally(group):
        return dict(n=len(group), added_fixed=sum(r["plus_fixed"] and not r["facts_fixed"] for r in group),
                    removed_fixed=sum(r["facts_fixed"] and not r["plus_fixed"] for r in group),
                    **{k: sum(r[k] for r in group) for k in fields})

    return dict(all=tally(authors), same=tally([a for a in authors if a["source"] in (0, 3)]),
                mixed=tally([a for a in authors if a["source"] in (1, 2)]), files=panels,
                patterns={k: dict(Counter(f["patterns"][k] for f in panels)) for k in ("facts", "plus")})


def diagnose(source):
    plan = load(source/"plan.json")
    rows, score = restore(plan, load(source/"actions.json"), load(source/"model-decisions.json"))
    limits = bounds(rows, score["pairs"])
    if limits["observed_excess_j"] != score["registered"]["excess_j"]:
        raise ValueError("Wrong source contrast")
    return dict(exploratory=True, model_calls=0, coarse_log=limits, reversed_goals=crossing(score["pairs"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnose(args.source))
