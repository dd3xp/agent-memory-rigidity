"""Match the observable v35 actions in a four-way comparison, without replay."""

from dataclasses import dataclass
from itertools import combinations

from .acquisition_roles import read, require
from .opposed_sources import BANKS, release

ORDERS = ("replay_then_select", "select_then_replay")


@dataclass(frozen=True)
class Trace:
    # Relative to the current product. 0 means delivered and None means no product.
    outcome: int | None
    reads: tuple[str, ...]
    work: int
    route: tuple | None
    writer: str


def trace(row, raw, path):
    steps = path["path"]
    commands = [tuple(command.split()) for command in (raw["commands"] or [])[:len(steps)]]
    require(len(commands) == len(steps) == int(row["executed"]), "Inconsistent executed prefix")
    require(all(q[0] == p["action"] for q, p in zip(commands, steps)), "Wrong path action")
    work = sum(p["cost"] for p in steps)
    require(work == path["work"] == int(row["work"]), "Inconsistent work")
    require(int(row["total"]) == work + int(row["catalog"]), "Catalog charge")
    published = row["published_orders"]
    outcome, route = None, None
    if published:
        require(len(steps) >= 2 and commands[-1] == ("publish",) and
                steps[-2]["status"] == "materialized", "No materialized product")
        method, east, west = commands[-2]
        product = 2 * ORDERS.index(east) + ORDERS.index(west)
        require(product == int(published), "Published arguments changed")
        outcome = product ^ int(row["target"])
        require(steps[-1]["status"] == ("rejected" if outcome else "published"), "Acceptance flag")
        if len(commands) == 4 and all(p["status"] == "read" for p in steps[:2]):
            # Keep the ordered file identifiers, actual method, all four costs and catalog.
            # Strip only the two operation order arguments and their consequences.
            route = (commands[0], commands[1], method, tuple(p["cost"] for p in steps), int(row["catalog"]))
    require((outcome == 0) == path["delivered"] == (row["delivered"] == "True"), "Delivery mismatch")
    require((outcome is None) == (path["submitted"] is None), "Missing product")
    return Trace(outcome, tuple(q[1] for q in commands if q[0] == "read"), work, route, row["source"])


def reconstruct(observed):
    root = release(35)
    actions = read(root / "actions.json")["decisions"]
    paths = read(root / "analysis/paths.json")
    commands = {x["slot"]: x for x in actions}
    require(len(actions) == len(commands) and commands.keys() == paths.keys() == observed.keys(),
            "Different slot sets")
    traces = {}
    for slot, r in observed.items():
        key = (r["block"], r["scene"], r["width"], r["mode"], r["view"])
        require(key not in traces, "Duplicate trace")
        traces[key] = trace(r, commands[slot], paths[slot])
    return traces


def comparisons(traces, before, after, width):
    scenes = sorted({key[:3] for key in traces if width == "all" or key[2] == str(width)})
    for scene in scenes:
        for arm, side in (("west", 1), ("east", 2)):
            first, last, ref0, ref1 = (traces[(*scene, mode, arm_name)]
                                      for arm_name in (arm, "fixed_history")
                                      for mode in (before, after))
            require(first.writer and first.writer == last.writer and not ref0.writer and not ref1.writer,
                    "Unmatched writer")
            yield scene, side, first, last, ref0, ref1


def summarize(positions):
    matched = reverse = both = eligible = total = 0
    own = equal_work = equal_reads = same_route = 0
    correct = opposite = double = 0
    blocks, writers, distinct, unique_refs = set(), set(), set(), set()
    for scene, side, a, b, ref0, ref1 in positions:
        total += 1
        hit = a.outcome == side and b.outcome == 0
        if hit:
            own += 1
            equal_work += a.work == b.work
            equal_reads += a.reads == b.reads
            same_route += a.route is not None and a.route == b.route
        if ref0.outcome != 0 or ref1.outcome != 0:
            continue
        both += 1
        if a.route is None or not (a.route == b.route == ref0.route == ref1.route):
            continue
        eligible += 1
        unique_refs.add(scene)
        if hit:
            matched += 1
            distinct.add(scene)
            blocks.add(scene[0])
            writers.add(a.writer)
        reverse += a.outcome == 0 and b.outcome == side
        correct += a.outcome == b.outcome == 0
        opposite += a.outcome == (side ^ 3) and b.outcome == 0
        double += a.outcome == 3 and b.outcome == 0
    other = eligible - matched - reverse - correct - opposite - double
    return dict(positions=total, old_to_correct=own, equal_work=equal_work, equal_reads=equal_reads,
                equal_stale_routes=same_route, off_both_correct=both, four_routes_equal=eligible,
                unique_comparable_scenes=len(unique_refs), four_old_to_correct=matched,
                four_correct_to_old=reverse, four_opposite_to_correct=opposite,
                four_both_wrong_to_correct=double, four_both_correct=correct, four_other=other,
                affected_scenes=len(distinct), affected_blocks=len(blocks), affected_writers=len(writers))


def table(observed):
    traces = reconstruct(observed)
    return [dict(before=a, after=b, width=w, **summarize(comparisons(traces, a, b, w)))
            for a, b in combinations(BANKS, 2) for w in ("all", 1, 2, 3, 4)]
