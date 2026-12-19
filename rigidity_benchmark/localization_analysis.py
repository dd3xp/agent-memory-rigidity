"""Verify v15 trajectories and tabulate the single registered paired endpoint."""
from collections import Counter
from copy import deepcopy
from math import comb

from .competitive_episode import completion
from .localization_design import CALL_CAP, SITES, SOURCE, STUDY, make_plan
from .localization_trial import key
from .persistence_recovery import first_order
from .persistence_replay import sanitize
from .persistence_routes import transition
from .persistence_trial import partial
from .post_catalog_replay import execute_turn

OUTCOMES = ("switch", "repeat", "none")
METRICS = (*OUTCOMES, "delivery", "direct", "reset", "changed_workspace", "same_files_elsewhere",
           "changed_method", "repeat_after_move", "work", "actions")


def score(site, spec, item, row, call):
    parent, _, data = site
    task = deepcopy(parent)
    state = row["state"]
    expected = task.graph_state() | dict(slot=item["slot"], turn=3, trace_position=len(task.trail),
                                         catalog_known=True, minimum=completion(task, 1))
    if (any(state[k] != v for k, v in expected.items())
            or any(call[k] != state[k] for k in ("slot", "request_sha256", "content_sha256", "payload_sha256"))
            or call["arm"] != key(item) or call["model"] != SOURCE or call["turn"] != 3
            or call["reported_effort"] not in ("high", None)
            or call["folder"] != spec["folder"] or call["block"] != spec["block"]):
        raise ValueError("Different site, action boundary or ledger")
    trace = row["result"]["trace"]
    stop = execute_turn(task, call, "tool_feedback" in state, trace)
    edge = partial(task, state, stop or "decision_budget", data["second"]["result"])
    if sanitize(edge) != row:
        raise ValueError("Inconsistent outcome, trace or charge")
    choice = first_order(trace, spec["rejected_order"])
    move = transition(task.case, parent.trail[-2], trace)
    changed = move["route"] in ("changed_workspace_only", "changed_method")
    if choice != move["choice"]:
        raise ValueError("Order audit disagrees")
    return {k: int(choice == k) for k in OUTCOMES} | dict(
        delivery=int(task.published), direct=int(task.published and len(trace) == 2),
        reset=int(any(e["action"] == ["reset"] for e in trace)),
        changed_workspace=int(changed), same_files_elsewhere=int(changed and move["identical_inputs"]),
        changed_method=int(move["route"] == "changed_method"),
        repeat_after_move=int(changed and choice == "repeat"),
        work=row["result"]["additional_work"], actions=len(trace))


def replay(sites, plan, report, calls):
    if (report["study"] != STUDY or plan != make_plan(sites) or len(calls) != CALL_CAP
            or len({r["slot"] for r in calls}) != CALL_CAP):
        raise ValueError("Invalid assignment or incomplete decisions")
    rows = []
    for i, (spec, out) in enumerate(zip(plan["schedule"], report["sites"], strict=True)):
        name = spec["folder"]
        if name != out["folder"] or set(out["results"]) != {key(s) for s in spec["sequence"]}:
            raise ValueError("Missing an assigned arm")
        row = {k: spec[k] for k in ("folder", "block", "panel", "level", "current")}
        row["first_visibility"] = spec["sequence"][0]["note"]
        for arm in ("keep", "withdraw"):
            row[arm+"_first"] = next(v["notice"] for v in spec["sequence"] if v["note"] == arm)
        for j, item in enumerate(spec["sequence"]):
            arm = key(item)
            row[arm] = score(sites[name], spec, item, out["results"][arm], calls[4*i+j])
        rows.append(row)
    return rows


def contrast(rows, arm):
    pairs = [(r[arm+"_receipt"], r[arm+"_verified"]) for r in rows]
    n = len(pairs)
    totals = {k: {m: sum(p[j][m] for p in pairs) for m in METRICS}
              for j, k in enumerate(("receipt", "verified"))}
    changes = {m: sum(a[m]-b[m] for a, b in pairs) for m in METRICS}
    def label(r):
        if sum(r[k] for k in OUTCOMES) != 1:
            raise ValueError("Ambiguous first choice")
        return next(k for k in OUTCOMES if r[k])
    cells = Counter((label(a), label(b)) for a, b in pairs)
    matrix = {a: {b: cells[a, b] for b in OUTCOMES} for a in OUTCOMES}
    return dict(n=n, totals=totals, receipt_to_verified=matrix, receipt_minus_verified=changes,
                repeat_reduction=changes["repeat"]/n if n else None,
                switches_recovered=cells["repeat", "switch"]-cells["switch", "repeat"])


def describe(rows):
    kept, hidden = (contrast(rows, a) for a in ("keep", "withdraw"))
    interaction = kept["repeat_reduction"]-hidden["repeat_reduction"] if rows else None
    return dict(keep=kept, withdraw=hidden, descriptive_interaction=interaction)


def summary(rows):
    if len(rows) != SITES or len({r["folder"] for r in rows}) != SITES:
        raise ValueError("Incomplete paired endpoint")
    full = describe(rows)
    keep = full["keep"]
    t = keep["receipt_to_verified"]
    a = t["repeat"]["switch"] + t["repeat"]["none"]
    b = t["switch"]["repeat"] + t["none"]["repeat"]
    discordant = a+b
    extreme = sum(comb(discordant, i) for i in range(discordant+1)
                  if abs(2*i-discordant) >= abs(a-b))
    primary = dict(only_receipt=a, only_verified=b, extreme=extreme, permutations=2**discordant,
                   p_two_sided=extreme/(2**discordant), reduction=(a-b)/SITES,
                   net_corrective_switches=keep["switches_recovered"])
    groups = {str(k): describe([r for r in rows if r["block"] == k]) for k in range(1, 7)}
    directions = {k: describe([r for r in rows if r["current"] == k]) for k in ("A", "B")}
    omitted = {str(k): describe([r for r in rows if r["block"] != k]) for k in range(1, 7)}
    order = {field: {v: describe([r for r in rows if r[field] == v])
                     for v in sorted({r[field] for r in rows})}
             for field in ("keep_first", "withdraw_first", "first_visibility")}
    return dict(study=STUDY, primary=primary, all_sites=full, by_block=groups,
                by_current=directions, leave_one_block_out=omitted, presentation=order)
