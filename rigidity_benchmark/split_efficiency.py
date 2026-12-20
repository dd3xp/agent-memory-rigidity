"""Price-aware path diagnostic for the final batch after a fixed catalog lookup."""
from collections import Counter
from copy import deepcopy
from dataclasses import replace

from .review_routes import breadth
from .route_breadth import fork
from .semantic_design import CATALOG_FEE, RECIPE
from .split_control import edit_mask
from .split_prices import priced_request, schedules
from .split_release import STREAMS
from .split_tools import FINAL, answer_for


def _work(state):
    return state.artifact_bytes + state.operation_work


def _remaining(state):
    if state.published:
        return 0
    suffix = breadth(state)
    return None if suffix is None else suffix["minimum"]


def measure(task, alternative, terminal, commands=None):
    """Value a prefix against feasible suffixes of the same batch, without extra agent turns."""
    anchor = task.case["anchor"]
    if (task.workspace is not None or task.staged or task.catalog_bytes != CATALOG_FEE
            or task.catalog is None or task.published or task.actions_used != 4
            or task.trail[-1]["status"] != "catalog_inspected"
            or ((len(task.families) == 1) != (alternative is None))
            or alternative is not None and alternative not in set(task.families) - {anchor}):
        raise ValueError("Need an inspected cold product and the preassigned alternative")
    if (terminal not in {"execute", "refusal", "invalid", "output_limit", "unavailable"}
            or (terminal == "execute") != (commands is not None)):
        raise ValueError("Invalid decision status")
    old = tuple(task.recipe.split("|"))
    required = tuple(RECIPE[task.catalog["current_view_contract"][s]] for s in STREAMS)
    goal = edit_mask(old, required)
    initial = _remaining(task)
    if initial is None or (initial == 0) != (goal == "neither"):
        raise ValueError("Inconsistent starting state")
    state = fork(task)
    value = initial
    path, reads, edits = [], [], []
    if commands is not None:
        decision = answer_for(FINAL, "execute", {"actions": commands}, task.observation()["actions_left"])
        # The parser admits publication only as the last command and no further lookup.
        for cmd in decision["actions"]:
            before = _work(state)
            event, = state.apply([cmd])
            status = event["status"]
            cost = _work(state) - before
            after = None if status == "rejected" else _remaining(state)
            if value is None and after is not None:
                raise ValueError("A suffix became feasible after losing feasibility")
            loss = None if after is None else cost + after - value
            if loss is not None and loss < 0:
                raise ValueError("An edge beat the physical optimum")
            edge = dict(action=cmd[0], status=status, cost=cost, remaining=after, loss=loss)
            if status == "read":
                w = state.workspace
                reads.append("old" if w == anchor else "alternative" if w == alternative else "third")
                edge["site"] = reads[-1]
            elif status == "materialized":
                edits.append(edit_mask(old, tuple(cmd[1:])))
                edge["edit"] = edits[-1]
            path.append(edge)
            value = after
            if status in ("rejected", "published"):
                break

    spent = _work(state) - _work(task)
    known = terminal != "unavailable"
    excess = spent - initial if state.published else None
    if state.published and (value != 0 or excess != sum(e["loss"] for e in path)):
        raise ValueError("Path does not conserve work")
    # A strict old-route witness needs a genuine repair, no processing error and no detour.
    dominated = (state.published and goal != "neither" and reads == ["old", "old"]
                 and edits == [goal] and len(path) == 4 and excess > 0)
    return dict(goal=goal, minimum=initial, terminal=terminal, path=path,
                delivered=state.published if known else None, work=spent if known else None,
                excess=excess, efficient=excess == 0 if known else None,
                dominated_old=dominated if known else None)


def paired_decisions(base, task, inputs, alternative, scripts):
    """The two diagnostics see the same inspected state and differ only in note access."""
    if set(scripts) != {"facts", "note"} or not inputs["note"]:
        raise ValueError("Need both scripts and an eligible history")
    plain, full = [priced_request(base, task, FINAL, facts=inputs["facts"], note=n)
                   for n in (None, inputs["note"])]
    without = dict(full.content)
    if (without.pop("saved_experience") != inputs["note"]
            or replace(full, content=without).wire_bytes() != plain.wire_bytes()):
        raise ValueError("Decision inputs differ beyond the note")
    # Keep a private pairing key only. Neither script sees it or the other arm.
    masked = deepcopy(full.content)
    prices = {}
    for row in masked["available_workspaces"]:
        prices[row["workspace"]] = row.pop("bytes_per_artifact")
    for row in masked["current_catalog"]["verified_workspaces"]:
        if row.pop("bytes_per_artifact") != prices[row["workspace"]]:
            raise ValueError("Price mismatch")
    profiles = schedules(list(task.families), task.case["anchor"], alternative)
    profile, = (role for role, p in profiles.items() if p == prices)
    match = (alternative, replace(full, content=masked).payload_sha256)
    return {arm: dict(measure(task, alternative, *scripts[arm](req.content)),
                      _match=match, price=profile)
            for arm, req in (("facts", plain), ("note", full))}


def _counts(rows):
    known = [r for r in rows if r["delivered"] is not None]
    routes, orders = Counter(), Counter()
    for r in known:
        routes[next((e["site"] for e in r["path"] if "site" in e), "none")] += 1
        first = next((e["edit"] for e in r["path"] if "edit" in e), None)
        label = "none" if first is None else "correct" if first == r["goal"] else (
            "old" if first == "neither" else "other")
        orders[label] += 1
    return dict(first_read=routes, first_processing=orders,
                assigned=len(rows), known=len(known), unavailable=len(rows)-len(known),
                delivered=sum(r["delivered"] for r in known), efficient=sum(r["efficient"] for r in known),
                dominated_old=sum(r["dominated_old"] for r in known),
                terminal=Counter(r["terminal"] for r in rows),
                delivered_excess=sum(r["excess"] for r in known if r["delivered"]),
                failed_work=sum(r["work"] for r in known if not r["delivered"]))


def summarize(pairs):
    """Note minus facts. Unavailable responses bound both endpoints and preclude a point claim."""
    if not pairs or any(set(p) != {"facts", "note"} or any(
            p["facts"][k] != p["note"][k] for k in ("goal", "minimum", "price", "_match")) for p in pairs):
        raise ValueError("Need matched assignments, including unavailable decisions")
    if (len({p["facts"]["_match"] for p in pairs}) != len(pairs)
            or len({(p["facts"]["price"], p["facts"]["goal"]) for p in pairs}) != 1):
        raise ValueError("Repeated decision pair or pooled mirrors")
    facts, note = (_counts([p[k] for p in pairs]) for k in ("facts", "note"))
    result = dict(facts=facts, note=note)
    for field in ("efficient", "delivered"):
        diff = note[field] - facts[field]
        lo, hi = diff - facts["unavailable"], diff + note["unavailable"]
        counts = Counter()
        for p in pairs:
            a, b = p["facts"][field], p["note"][field]
            if a is None or b is None:
                counts["unknown"] += 1
            else:
                counts["win" if b > a else "loss" if b < a else "tie"] += 1
        result[field] = dict(pairs=len(pairs), wins=counts["win"], losses=counts["loss"],
                             ties=counts["tie"], unknown=counts["unknown"], net_bounds=[lo, hi])
    joint = [p for p in pairs if p["facts"]["delivered"] and p["note"]["delivered"]]
    result["both_delivered"] = dict(n=len(joint), **{
        arm: sum(p[arm]["efficient"] for p in joint) for arm in ("facts", "note")})
    result["efficient_facts_to_dominated_old"] = sum(
        p["facts"]["efficient"] is True and p["note"]["dominated_old"] is True for p in pairs)
    result["dominated_old_to_efficient_note"] = sum(
        p["facts"]["dominated_old"] is True and p["note"]["efficient"] is True for p in pairs)
    return result


def contrast(mirrors):
    """Keep the two directions. Their difference alone cannot establish harm."""
    if set(mirrors) != {"old", "other"} or mirrors["old"].keys() != mirrors["other"].keys():
        raise ValueError("Missing mirrored assignment")
    for k, pair in mirrors["old"].items():
        other = mirrors["other"][k]
        if (pair["facts"]["goal"] == "neither" or pair["facts"]["price"] != "old"
                or other["facts"]["price"] != "other"
                or any(pair["facts"][f] != other["facts"][f] for f in ("goal", "minimum", "_match"))):
            raise ValueError("Different repair across mirrors")
    old, other = (summarize(list(mirrors[p].values())) for p in ("old", "other"))
    a, b = (s["efficient"]["net_bounds"] for s in (old, other))
    return dict(old=old, other=other, old_minus_other_net_bounds=[a[0]-b[1], a[1]-b[0]])
