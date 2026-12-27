"""Reconcile decisions separately for each released v60–62 condition."""

from .advance62_paths import ARMS
from .inspection_timing import Graph, ROOT, STAGE, State


def require(ok):
    if not ok:
        raise ValueError("Inconsistent released ledger or experimental design")


def reconcile(cell, n, *, kind, minimum, action=None):
    """A dash in a figure corresponds to None, never to a zero loss."""
    facts, proc = (cell[k] for k in ARMS)
    pair = cell["pairs"]
    assigned = kind == "assigned"
    old = kind in ("lookup", "listed")
    require(old or assigned or kind == "free")
    require(n == pair["joint"] and all(a["delivery" if old else "delivered"] == n
                                      for a in (facts, proc)))
    require(all(a["failed_cost" if old else "incomplete_cost"] == 0 for a in (facts, proc)))
    if not old:
        require(pair["observed"] == n and pair["missing"] == 0)
        require(all(a["entered"] == n for a in (facts, proc)))
    if assigned:
        require(facts["first_gap"] == proc["first_gap"] == 0)
    if kind == "listed":
        require(facts["opening_loss"] == proc["opening_loss"] == 0)
    if action is None:
        require(kind == "listed" and facts["lookup"] == proc["lookup"] == 0)
    else:
        require(all(0 <= a[action] <= n for a in (facts, proc)))

    def difference(field, reported):
        delta = proc[field] - facts[field]
        require(pair[reported] == delta)
        return delta

    first = second = None
    if old:
        if kind == "lookup":
            first = difference("opening_loss", "opening_gap")
        end = difference("final_loss", "final_gap")
    else:
        if not assigned:
            first = difference("first_gap", "first_gap")
        second = difference("second_gap", "second_gap")
        end = difference("final_gap", "final_gap")
    total = difference("completed_cost", "joint_gap")
    require(total == (first or 0) + (second or 0) + end)
    for side in (facts, proc):
        keys = ("opening_loss", "final_loss") if old else ("first_gap", "second_gap", "final_gap")
        require(all(side[name] >= 0 for name in keys))
        require(side["completed_cost"] == n*minimum + sum(side[name] for name in keys))
        require(0 <= side["optimum"] <= n)

    return dict(kind=kind, complete_pairs=n, action=action, best=minimum,
                checks=[facts[action], proc[action]] if action else None,
                optimum=[facts["optimum"], proc["optimum"]],
                bills=[facts["completed_cost"], proc["completed_cost"]],
                opening=first, second=second, final=end, excess=total)


def timing_floor(loss, free):
    g = Graph(loss)
    # Add back the two deposits only if they were already paid.
    if free:
        return g.value(ROOT)
    return g.value(State((STAGE[0],))) + g.charge(ROOT, STAGE[0], 0)*2


def ledger(search, timing, prepaid):
    """No common total. Preserve originally different opportunities and units."""
    for stats, count in ((search, 6), (timing, 4), (prepaid, 5)):
        require(len(stats["cells"]) == count and stats["retained"] == 8 and stats["pairs"] == 8*count)
    lookup, timed, fixed = {}, {}, {}
    for key in ("gate-changed-2", "gate-changed-10", "gate-changed-14", "gate-stable-2",
                "listed-changed-2", "listed-changed-10"):
        mode, change, fee = key.split("-")
        old = 22 if change == "stable" else 34
        minimum = min(old, 22 + int(fee))
        listed = mode == "listed"
        lookup[key] = reconcile(search["cells"][key], 8, minimum=minimum,
                                kind="listed" if listed else "lookup",
                                action=None if listed else "lookup")
    for start in ("free", "assigned"):
        for loss in (4, 10):
            key = f"{start}-{loss}"
            timed[key] = reconcile(timing["cells"][key], 8, kind=start,
                                   minimum=timing_floor(loss, start == "free"),
                                   action="inspect_first" if start == "free" else "inspect_second")
    for key in ("A4", "B4", "C4", "B10", "C10"):
        fixed[key] = reconcile(prepaid["cells"][key], 8, kind="assigned",
                               minimum=timing_floor(int(key[1:]), False), action="inspect_second")
    return {"v60": lookup, "v61": timed, "v62": fixed}
