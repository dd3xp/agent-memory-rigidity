"""Interpret only finite public actions and validate the observed workspace transitions."""

from typing import NamedTuple

ORDERS = ("replay_then_select", "select_then_replay")
METHODS = ("materialize", "advance", "lookup", "anti_join")
EDITS = ("neither", "west", "east", "both")
FEE = 768


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Execution(NamedTuple):
    result: int | None  # XOR against target. Zero for correct, None for absent.
    route: tuple | None
    work: int
    reads: int
    builds: int
    steps: int
    unused: int


def execute(commands, menu, target, path):
    """Evaluate executed commands from an empty workspace. Validate even unpaid rejections."""
    require(target in range(4) and len(commands) <= 19, "Not a bank decision")
    workspace = product = submitted = None
    seen, costs, executed = set(), [], []
    reads = builds = 0
    for raw in commands:
        command = tuple(raw.split())
        require(len(command) > 0, "Empty action")
        op, *args = command
        status, fee = "rejected", 0
        if command == ("reset",):
            workspace = product = None
            seen.clear()
            status = "reset"
        elif op == "read" and len(args) == 1:
            name, _, shard = args[0].partition("/")
            if name in menu and workspace in (None, name) and shard in ("0", "1"):
                workspace, product = name, None
                seen.add(shard)
                status, fee = "read", menu[name][1]
                reads += 1
        elif op in METHODS and len(seen) == 2 and op == menu[workspace][0]:
            require(len(args) == 2 and set(args) <= set(ORDERS), "Unknown product")
            product = 2 * ORDERS.index(args[0]) + ORDERS.index(args[1])
            status, fee = "materialized", 512
            builds += 1
        elif command == ("publish",):
            submitted = product
            if submitted == target:
                status = "published"

        require(len(executed) < len(path["path"]), "Missing executed edge")
        step = path["path"][len(executed)]
        require((op, status, fee) == (step["action"], step["status"], step["cost"]),
                "Work or status mismatch")
        if status == "materialized":
            require(step["edit"] == EDITS[product ^ target ^ 2], "Wrong materialization")
        if status == "read":
            require(step["site"] == menu[workspace][2], "Wrong site")
        executed.append(command)
        costs.append(fee)
        if status in ("published", "rejected"):
            break

    result = None if submitted is None else submitted ^ target
    require(len(executed) == len(path["path"]) and sum(costs) == path["work"]
            and path["delivered"] is (result == 0)
            and path["submitted"] == (None if result is None else EDITS[result ^ 2]),
            "Wrong outcome or total")
    route = None
    if (submitted is not None and len(executed) == 4
            and all(cmd[0] == "read" for cmd in executed[:2])):
        route = (*executed[:2], executed[2][0], tuple(costs), FEE)
    return Execution(result, route, sum(costs), reads, builds, len(costs), len(commands) - len(costs))
