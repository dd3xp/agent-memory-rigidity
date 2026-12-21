"""Which failures lack a processing choice? Public, post-hoc controls for v34-v36.

The counterfactual replaces execution mechanics only. A missing argument pair
ranges over all four completions. No inference about hidden reasoning is made.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.build_reuse import digest
from .common34_design import VIEWS
from .diversity_state import sites
from .pair36_switch import BATCHES, FILES, READERS
from .rebuild_state import EmptyGraph, LEFT
from .runner import load, save
from .selective_graph import EMPTY, METHODS
from .split_release import PAIRS


def terminal_pair(commands):
    """A syntactic choice can follow a rejected step. Do not scan discarded work."""
    tail = (commands or [])[:]
    if tail and tail[-1] == "publish":
        tail.pop()
    if not tail or tail[-1].split()[0] not in METHODS:
        return None
    return PAIRS.index(tuple(tail[-1].split()[1:]))


def complete(graph):
    """Put each possible pair into a complete route at the first available site."""
    name = next(iter(graph.menu))
    method = graph.menu[name][0]
    outcomes = []
    for a, b in PAIRS:
        batch = [f"read {name}/0", f"read {name}/1", f"{method} {a} {b}", "publish"]
        out = graph.evaluate("execute", batch)
        if out["submitted"] is None or out["work"] != out["minimum"]:
            raise ValueError("Completion does not isolate the order arguments")
        outcomes.append(out["delivered"])
    if sum(outcomes) != 1:
        raise ValueError("Expected exactly one correct order pair")
    return outcomes


def boundary(graph, commands):
    """Stop before the first rejected action, or just after the last legal action.

    The run has already ended. The suffix is feasible at that earlier state if
    the remaining commands could be chosen again, never a second model turn.
    """
    state, used, work = EMPTY, 0, 0
    stop, fix = "ended", None
    for i, cmd in enumerate(commands):
        status, cost, nxt = graph.step(state, cmd)
        if status == "published":
            raise ValueError("Expected an incomplete path")
        if status == "rejected":
            op = cmd.split()[0]
            stop = "rejected_" + ("method" if op in METHODS else op)
            site, mask, _ = state
            if (op in METHODS and mask in (1, 2) and graph.menu[site][0] == op
                    and len(commands) < LEFT):
                # Insert one still-missing file. Keep the original operation,
                # arguments, method, sites and all other commands unchanged.
                def insert(shard):
                    edit = commands[:i] + [f"read {site}/{shard}"] + commands[i:]
                    return graph.evaluate("execute", edit)
                duplicate = insert(mask - 1)
                if duplicate["path"][-1]["status"] != "rejected" or duplicate["submitted"] is not None:
                    raise ValueError("Duplicating the known shard should fail")
                amended = insert(2 - mask)
                fix = ("delivered" if amended["delivered"] else
                       "wrong" if amended["submitted"] is not None else "no_product")
            break
        state, used, work = nxt, used + 1, work + cost
    left = LEFT - used
    minimum = graph.distance(state, left)
    shortest = next((k for k in range(1, left + 1) if graph.distance(state, k) is not None), None)
    if (shortest is None) != (minimum is None):
        raise ValueError("Inconsistent action and work distances")
    return dict(stop=stop, legal_prefix=used, remaining_actions=left, work_spent=work,
                min_suffix_actions=shortest, min_suffix_work=minimum, inserted_read=fix)


def endpoints(graph, row):
    obs, cmds = row["outcome"], row["commands"]
    if obs != graph.evaluate(obs["terminal"], cmds):
        raise ValueError("Outcome mismatch")
    choice = terminal_pair(cmds)
    published = obs["submitted"] is not None
    choices = complete(graph)
    if choices.index(True) != row["target"]:
        raise ValueError("Wrong target")
    if published and (choice is None or choices[choice] != obs["delivered"]):
        raise ValueError("Submitted order missing or inconsistent")
    result = "delivered" if obs["delivered"] else "wrong" if published else "absent"
    trace = None if published or not cmds else boundary(graph, cmds)
    if trace and trace["work_spent"] != obs["work"]:
        raise ValueError("Incorrect prefix")
    return dict(slot=row["slot"], arm=row["arm"], width=row["width"], actual=result,
                decoded=bool(cmds), terminal_pair=choice,
                scheduled_correct=None if choice is None else choices[choice],
                wrote_method=any(c.split()[0] in METHODS for c in cmds or []), boundary=trace)


def counts(rows):
    actual = Counter(r["actual"] for r in rows)
    missing = [r for r in rows if r["actual"] == "absent"]
    traces = [r["boundary"] for r in missing if r["boundary"] is not None]
    choices = Counter(r["scheduled_correct"] for r in rows)
    lo, hi = choices[True], len(rows) - choices[False]
    if not actual["delivered"] <= lo <= hi <= len(rows) - actual["wrong"]:
        raise ValueError("Impossible completion bounds")
    return dict(n=len(rows), actual=dict(actual), complete_range=[lo, hi],
                missing_pair=choices[None], undecoded=sum(not r["decoded"] for r in missing),
                decoded_without_method=sum(r["decoded"] and not r["wrote_method"] for r in missing),
                stops=dict(Counter(t["stop"] for t in traces)),
                min_actions=dict(Counter(str(t["min_suffix_actions"]) for t in traces)),
                inserted_read=dict(Counter(t["inserted_read"] for t in traces if t["inserted_read"])))


def possible_nets(base, stale, use_args):
    """Sharp arithmetic sets for a post-processor, not sampling intervals."""
    def limits(cell):
        if use_args:
            lo, hi = cell["complete_range"]
        else:
            lo = cell["actual"].get("delivered", 0)
            hi = lo + cell["actual"].get("absent", 0)
        return range(lo, hi + 1)
    return sorted({s - 2*f for s in limits(stale) for f in limits(base)})


def summarize(rows):
    f, m, e, w = VIEWS
    groups = {arm: counts([r for r in rows if r["arm"] == arm]) for arm in VIEWS}
    if len({r["n"] for r in groups.values()}) != 1 or len(rows) != 4 * groups[f]["n"]:
        raise ValueError("Expected four balanced arms")
    stale = counts([r for r in rows if r["arm"] in (e, w)])
    # Both comparisons share one F response per scene, even at the extremes.
    net = stale["actual"].get("delivered", 0) - 2 * groups[f]["actual"].get("delivered", 0)
    any_missing = possible_nets(groups[f], stale, False)
    with_pair = possible_nets(groups[f], stale, True)
    if net not in any_missing or not set(with_pair) <= set(any_missing):
        raise ValueError("Invalid sensitivity sets")
    contrast = dict(actual_net=net, denominator=stale["n"],
                    free_missing_nets=any_missing, keep_terminal_pair_nets=with_pair)
    return dict(groups=groups, old_minus_no_note=contrast,
                absent=[r for r in rows if r["actual"] == "absent"])


def analyze(root):
    result = {}
    for i, (study, read) in enumerate(zip(BATCHES, READERS, strict=True)):
        files = [root/study/name for name in FILES]
        plan, actions, ledger = map(load, files)
        rows, *_ = read(plan, actions, ledger)
        panels = {g["name"]: g["menu_seed"] for g in plan["schedule"]}
        if len(rows) != (128, 192, 128)[i] or plan["actions_left"] != LEFT:
            raise ValueError("Unexpected design")
        groups = defaultdict(list)
        for r in rows:
            menu = sites(panels[r["group"]], r["width"], r["rotation"])
            graph = EmptyGraph(menu, PAIRS[r["reference"]], r["goal"])
            groups[r.get("mode", ("common", None, "split")[i])].append(endpoints(graph, r))
            graph.distance.cache_clear()
        result[study] = dict(sha256={p.name: digest(p.read_bytes()) for p in files},
                             modes={k: summarize(v) for k, v in groups.items()})
    return dict(posthoc=True, decisions=448, model_calls=0, results=result)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.input))
