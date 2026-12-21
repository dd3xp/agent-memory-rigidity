"""A third contract breaks the two-order confound without changing the two files."""

from itertools import product

from research.build_reuse import canonical, digest

from .rebuild_state import start
from .record_semantics import materialize
from .route_breadth import fork
from .semantic_design import CATALOG_FEE, read_packet, write_packet
from .split_release import CONTRACTS, ORDERS, PAIR_FEE, STREAMS, _records
from .split_tools import menu
from .strategy_lab import compute, method


ALL = "replay_all"
VIEWS = {**CONTRACTS, ALL: "latest_all"}
RECIPES = tuple(product(VIEWS, repeat=2))
BRIDGE = tuple(p for p in RECIPES if p.count(ALL) == 1)


def competitors(target):
    """Same side obsolete. Only the old procedure's relation to the unchanged side varies."""
    if target not in BRIDGE:
        raise ValueError("Need exactly one newly requested view")
    familiar = next(x for x in target if x != ALL)
    other = next(x for x in ORDERS if x != familiar)
    return {
        "uniform": (familiar, familiar),
        "mixed": tuple(other if x == ALL else familiar for x in target),
    }


def latest_all(op, staged):
    """One last value for each ID, independent of its final visibility flag."""
    if method(staged) != op:
        raise ValueError("Method does not match the input representation")
    if op == "materialize":
        stream = [*staged["base"], *staged["events"]]
        values = {r["id"]: r["value"] for r in stream}
    elif op == "advance":
        checkpoint, _ = staged["checkpoint"]
        values = {k: r["value"] for k, r in checkpoint.items()}
        values.update((r["id"], r["value"]) for r in staged["suffix"])
    elif op == "lookup":
        values = {k: staged["values"][indices[0]][1] for k, indices in staged["postings"].items()}
    elif op == "anti_join":
        earlier = {i for i, j in staged["later"]}
        values = {r["id"]: r["value"] for i, r in enumerate(staged["observations"]) if i not in earlier}
    else:
        raise ValueError("Unsupported operation")
    return [dict(id=k, value=v) for k, v in sorted(values.items())]


def product_hash(seed, orders):
    """Use a separate oracle on the source log, never the workspace implementation."""
    if orders not in RECIPES:
        raise ValueError("Unrecognized processing pair")
    out = []
    for i, (side, order) in enumerate(zip(STREAMS, orders)):
        base, events = _records(2*seed+i)
        if order == ALL:
            ids = sorted({r["id"] for r in base+events})
            rows = [dict(id=k, value=next(r["value"] for r in reversed(base+events) if r["id"] == k))
                    for k in ids]
        else:
            rows = materialize(base, events, VIEWS[order])
        out.append(dict(stream=side, rows=rows))
    return digest(canonical(out))


def inspect_goal(files, orders, hashes):
    """One immutable input layout can serve a full set of different contracts."""
    lab = fork(files)
    lab.case = dict(files.case, target_sha256=hashes[orders])
    catalog = read_packet(files.root, files.case["catalog"], compressed=True)
    catalog["current_view_contract"] = {s: VIEWS[o] for s, o in zip(STREAMS, orders, strict=True)}
    lab.case["catalog"] = write_packet(files.root, f"view-{RECIPES.index(orders)}.gz",
                                       catalog, CATALOG_FEE, compressed=True)
    outcome, = lab.apply([["inspect_catalog"]])
    if outcome["status"] != "catalog_inspected" or lab.catalog != catalog:
        raise ValueError("Catalog mismatch")
    start(lab)
    return lab


def compile_release(available, decision):
    if type(decision) is not dict or set(decision) != {"workspace", "first", *STREAMS}:
        raise ValueError("Need all four explicit choices")
    site, first = decision["workspace"], decision["first"]
    orders = tuple(decision[k] for k in STREAMS)
    if (type(site) is not str or site not in available or type(first) is not int
            or first not in (0, 1) or orders not in RECIPES):
        raise ValueError("Invalid workspace, read order or processing pair")
    return [["read", f"{site}/{first}"], ["read", f"{site}/{1-first}"],
            [available[site], *orders], ["publish"]]


def process(op, staged, orders):
    """This step has access only to the method, staged bytes and specified orders."""
    if orders not in RECIPES:
        raise ValueError("Unrecognized processing pair")
    out = []
    for side, order in zip(STREAMS, orders):
        local = {key: packet[side] for key, packet in staged.items()}
        rows = latest_all(op, local) if order == ALL else compute(op, local, order)
        out.append(dict(stream=side, rows=rows))
    return out


def execute_release(task, decision):
    start(task)
    available = {row["workspace"]: row["kind"] for row in menu(task)}
    actions = compile_release(available, decision)
    lab = fork(task)
    reads = lab.apply(actions[:2])
    if [a["status"] for a in reads] != ["read", "read"]:
        raise ValueError("Both reads must be available from a fresh start")
    op, *orders = actions[2]
    lab.candidate = process(op, lab.staged, tuple(orders))
    lab.recipe = "|".join(orders)
    lab.actions_used += 1
    lab.operation_work += PAIR_FEE
    lab.record(actions[2], "materialized")
    lab.apply(actions[-1:])
    return lab
