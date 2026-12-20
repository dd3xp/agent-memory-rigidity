"""Test whether menu diversity changes the viable path graph or the names of its edges."""
from argparse import ArgumentParser
from collections import Counter, deque
from itertools import product
from pathlib import Path

from .fixed_menu_control import layouts
from .rebuild_state import EmptyGraph, LEFT
from .runner import save
from .selective_graph import ALIASES, EMPTY, METHODS
from .split_release import PACKET_BYTES, PAIRS

COMMANDS = ("reset", "publish", "read unavailable",
            *("read "+v for v in sorted(ALIASES)),
            *(" ".join((op, *pair)) for op, pair in product(METHODS, PAIRS)))
SITES = ("w0", "w1", "w2", "w3")


def entries(kinds):
    return {s: (m, PACKET_BYTES, "old" if i == 0 else "alternative" if i == 1 else "third")
            for i, (s, m) in enumerate(zip(SITES, kinds, strict=True))}


def translate(state, command, before, after):
    """Swap the two relevant method labels at the current workspace. It is an involution."""
    site, mask, _ = state
    if mask != 3:
        return command
    source, target = before[site][0], after[site][0]
    op, *args = command.split()
    return " ".join([{source: target, target: source}.get(op, op), *args])


def check_pair(source, target):
    if (source.orders != target.orders or source.goal != target.goal or set(source.menu) != set(target.menu)
            or len(source.menu) != 4):
        raise ValueError("Changed workspace or product target")
    todo, seen = deque([EMPTY]), {EMPTY}
    counts = Counter()
    while todo:
        state = todo.popleft()
        translated = [translate(state, cmd, source.menu, target.menu) for cmd in COMMANDS]
        if len(set(translated)) != 35 or set(translated) != set(COMMANDS):
            raise ValueError("Missing command class")
        for command, new in zip(COMMANDS, translated, strict=True):
            old_result = source.step(state, command)
            if (target.step(state, new) != old_result or
                    translate(state, new, target.menu, source.menu) != command):
                raise ValueError("Different typed path, work or terminal")
            status, charge, nxt = old_result
            counts["edges"] += 1
            counts["renamed"] += int(command != new)
            counts["literal_differences"] += int(old_result != target.step(state, command))
            counts["nonterminal"] += int(status not in ("published", "rejected"))
            if status not in ("published", "rejected") and nxt not in seen:
                todo.append(nxt)
                seen.add(nxt)
        for left in range(LEFT+1):
            if source.distance(state, left) != target.distance(state, left):
                raise ValueError("Different feasible suffix or minimum work")
            counts["distance_pairs"] += 1
    counts["states"] = len(seen)
    if len(seen) != 29 or counts["edges"] != 1015 or counts["distance_pairs"] != 580:
        raise ValueError("Incomplete reachable graph")
    return dict(counts)


def routes(graph):
    """Count shortest successful action sequences and distinct methods that occur on them."""
    best = 2*PACKET_BYTES+512
    hits = Counter()
    for site, (op, _, _) in graph.menu.items():
        for first in (0, 1):
            for pair in PAIRS:
                actions = [f"read {site}/{first}", f"read {site}/{1-first}", " ".join((op, *pair)), "publish"]
                result = graph.evaluate("execute", actions)
                if result["delivered"]:
                    if result["work"] != best or len(result["path"]) != 4:
                        raise ValueError("Unequal successful path")
                    hits[op] += 1
    if (sum(hits.values()) != 8 or graph.distance(EMPTY, 3) is not None or
            graph.distance(EMPTY, 4) != best or graph.distance(EMPTY, LEFT) != best):
        raise ValueError("Different shortest successful routes")
    return dict(hits)


def check():
    totals = Counter()
    classes = {}
    for pattern in PAIRS:
        for goal in ("neither", "east", "west"):
            base = EmptyGraph(entries((METHODS[0],)*4), pattern, goal)
            for width, rotation, kinds in layouts():
                candidate = EmptyGraph(entries(kinds), pattern, goal)
                counts = check_pair(base, candidate)
                hits = routes(candidate)
                if len(hits) != width or counts["literal_differences"] != counts["renamed"]:
                    raise ValueError("Wrong method coverage")
                row = dict(width=width, rotation=rotation, optimal_by_method=hits, **counts)
                if row != classes.setdefault((width, rotation), row):
                    raise ValueError("Unexpected contract imbalance")
                totals.update(counts)
                candidate.distance.cache_clear()
            base.distance.cache_clear()
    return dict(synthetic_only=True, model_calls=0, worlds=120, comparison="four copies of A",
                command_classes=len(COMMANDS), remaining_budgets=LEFT+1, totals=dict(totals),
                layouts=[classes[k] for k in sorted(classes)])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check())
