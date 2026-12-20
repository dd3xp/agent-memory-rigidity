"""A finite, independent reconstruction of v20 decisions and remaining work.

Public trajectories carry file indices and order indices only. The graph is an
oracle for the physical goal, not evidence that an unseen rule could be inferred.
"""
from .acquisition_design import INSPECTIONS, assignments
from .semantic_design import CATALOG_FEE, MAX_ACTIONS
from .split_release import PACKET_BYTES, PAIRS, PAIR_FEE
from .strategy_lab import ALGORITHMS, MINIMUM, offers

GOALS = {p.lesson.owner: PAIRS.index(p.lesson.orders) for p in assignments()}
REJECTED = ("invalid_tool", "lookup_in_final", "output_limit", "refusal")
READ = ("read.0", "read.1")
RECIPES = {f"{name}.{i}": (name, i) for name in ALGORITHMS for i in range(len(PAIRS))}
COMMANDS = frozenset((*READ, *RECIPES, "unlisted", "publish", "reset"))


def encode(owner, episode, actions):
    """Remove all free-form aliases, including non-executed commands after a rejection."""
    lesson = assignments()[owner-1].lesson
    order = offers(lesson.seeds[episode-1]+37, "fixed", 1)
    alias, = [f"w{i}" for i, (op, fee) in enumerate(order) if op == "materialize" and fee == MINIMUM]
    files = {f"{alias}/{i}": op for i, op in enumerate(READ)}
    batch = []
    for action in actions:
        if action in (["reset"], ["publish"]):
            batch.append(action[0])
        elif len(action) == 2 and action[0] == "read":
            batch.append(files.get(action[1], "unlisted"))
        elif len(action) == 3 and action[0] in ALGORITHMS:
            batch.append(f"{action[0]}.{PAIRS.index(tuple(action[1:]))}")
        else:
            raise ValueError("Unexpected primitive")
    return batch


def distance(files, product, goal, left):
    """The shortest feasible suffix is publish, or fill missing inputs, compute, publish."""
    if product == goal:
        return 0 if left else None
    missing = 2-len(files)
    return missing*PACKET_BYTES + PAIR_FEE if left >= missing+2 else None


def trace(item, decision):
    if (set(decision) != {"slot", "batch", "rejection"} or decision["slot"] != item["slot"]
            or item["inspected"] != bool(INSPECTIONS[item["owner"]-1][item["episode"]-1])):
        raise ValueError("Unexpected decision or lookup")
    goal = GOALS[item["owner"]]
    batch, invalid = decision["batch"], decision["rejection"]
    left = MAX_ACTIONS - int(item["inspected"])
    if invalid is not None:
        if invalid not in REJECTED or batch != []:
            raise ValueError("Unaccepted decisions cannot have actions")
    elif (not isinstance(batch, list) or not 1 <= len(batch) <= left
          or any(a not in COMMANDS for a in batch) or "publish" in batch[:-1]):
        raise ValueError("Invalid finite batch")

    files, product = set(), None
    start = distance(files, product, goal, left)
    path = []
    delivered = False
    terminal = "invalid" if invalid in REJECTED[:2] else invalid
    for op in batch:
        before = distance(files, product, goal, left)
        left -= 1
        reason, work = None, 0
        if op in READ:
            files.add(op)
            product = None
            work, status = PACKET_BYTES, "read"
        elif op == "unlisted":
            status, reason = "rejected", "artifact_unavailable"
        elif op == "reset":
            files.clear()
            product, status = None, "reset"
        elif op == "publish":
            delivered = product == goal
            status = "published" if delivered else "rejected"
            reason = None if delivered else "incorrect_release"
        else:
            method, pair = RECIPES[op]
            if method != "materialize" or len(files) != 2:
                status, reason = "rejected", "wrong_inputs_or_orders"
            else:
                product, work, status = pair, PAIR_FEE, "materialized"
        after = 0 if delivered else (None if reason else distance(files, product, goal, left))
        slack = work+after-before if after is not None and before is not None else None
        if slack is not None and slack < 0:
            raise ValueError("Negative avoidable work")
        path.append(dict(command=op, status=status, reason=reason, files=len(files), product=product,
                         work=work, before=before, after=after, excess=slack))
        if reason or delivered:
            break

    if path:
        last = path[-1]
        if last["reason"] == "incorrect_release":
            terminal = "missing_product" if product is None else "wrong_product"
        else:
            terminal = {"published": "published", "reset": "ended_reset", "read": "ended_read",
                        "materialized": "ended_compute", "rejected": "rejected"}[last["status"]]
    total = sum(e["work"] for e in path)
    if delivered and total-start != sum(e["excess"] for e in path):
        raise ValueError("Path does not telescope")
    result = dict(terminal=terminal, delivered=delivered,
                  path=[dict(status=e["status"], reason=e["reason"]) for e in path],
                  lookup_work=CATALOG_FEE*int(item["inspected"]),
                  read_work=sum(e["work"] for e in path if e["status"] == "read"),
                  process_work=sum(e["work"] for e in path if e["status"] == "materialized"),
                  incremental_work=total)
    return dict(outcome=result, path=path, minimum=start, goal=goal, excess=total-start if delivered else None,
                unexecuted=len(batch)-len(path))
