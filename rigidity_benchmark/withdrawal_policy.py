"""Score four implementable note policies on all registered assignments."""
from collections import Counter
from math import comb

from .persistence_recovery import first_order
from .withdrawal_design import BLOCKS, EVALUATIONS, EXPOSURES, REPAIRS, schedule

POLICIES = ("bare", "once", "gate", "always")
TERMINAL = {"published", "decision_budget", "action_budget", "invalid_response",
            "model_invalid_tool", "model_output_limit", "model_blocked"}


def rejected(events):
    """Read only the last environment receipt, without consulting the current contract."""
    return bool(events and events[-1]["action"] == ["publish"]
                and events[-1]["status"] == "rejected" and events[-1].get("reason") == "incorrect_release")


def outcome(edge):
    r = edge["result"]
    if (edge["stop"] not in TERMINAL or r["status"] != edge["stop"]
            or r["exact"] is not (r["status"] == "published")
            or r["charged_work"] != r["artifact_bytes"] + r["catalog_bytes"] + r["operation_work"]):
        raise ValueError("Incomplete outcome or inconsistent charge")
    return dict(delivered=int(r["exact"]), work=r["charged_work"], actions=r["actions"], stop=edge["stop"])


def assigned(e):
    """The same realized path is credited to every policy that would have selected it."""
    prefix, branches = e["prefix"], e["branches"]
    reason = e["inspection"]["reason"]
    row = {k: e[k] for k in ("block", "folder", "learned", "current", "panel", "level")}
    row.update(changed=e["learned"] != e["current"], exposure=reason, trigger=False,
               paired=False, immediate=None, correction={})
    if prefix["stop"]:
        if branches or reason != prefix["stop"]:
            raise ValueError("Post-terminal exposure")
        return row | {k: outcome(prefix) for k in POLICIES}
    offered = reason == "offered"
    if (reason not in {"no_inspection", "no_note", "offered"}
            or prefix["result"]["catalog_inspected"] != (reason != "no_inspection")
            or set(branches) != (set(EXPOSURES) if offered else {"bare"})):
        raise ValueError("Exposed without an inspection or skipped assigned branch")
    for name, branch in branches.items():
        second, finals = branch["second"], branch["finals"]
        if second["stop"]:
            if finals:
                raise ValueError("Extra decision after terminal state")
            outcome(second)
        elif set(finals) != (set(REPAIRS) if name == "note" else {"bare"}):
            raise ValueError("Missing or extra final decision")
        for final in finals.values():
            outcome(final)
            if final["result"]["charged_work"] - final["result"]["additional_work"] != second["result"]["charged_work"]:
                raise ValueError("Incorrect prefix charge")
    bare = branches["bare"]
    row["bare"] = outcome(bare["finals"].get("bare", bare["second"]))
    if not offered:
        return row | {k: row["bare"] for k in POLICIES}
    note = branches["note"]
    second, finals = note["second"], note["finals"]
    row["immediate"] = {k: int(b["second"]["result"]["exact"]) for k, b in branches.items()}
    row["paired"] = bool(finals)
    events = second["result"]["trace"]
    row["trigger"] = bool(finals) and rejected(events)
    if row["trigger"]:
        old = second["result"]["recipe"]
        for arm, edge in finals.items():
            trace = edge["result"]["trace"]
            row["correction"][arm] = first_order(trace, old) if old else "no_prior_operation"
    row["once"] = outcome(finals.get("withdraw", second))
    row["always"] = outcome(finals.get("keep", second))
    row["gate"] = row["once"] if row["trigger"] else row["always"]
    return row


def contrast(rows, left="gate", right="always"):
    d = [r[left]["delivered"] - r[right]["delivered"] for r in rows]
    return dict(n=len(rows), wins=d.count(1), losses=d.count(-1), ties=d.count(0), net=sum(d),
                work=sum(r[left]["work"] - r[right]["work"] for r in rows))


def primary(rows):
    result = contrast(rows)
    different = result["wins"] + result["losses"]
    extreme = sum(comb(different, i) for i in range(different+1)
                  if abs(2*i-different) >= abs(result["net"]))
    # Only final pair order was randomized here. Shared outcomes add no randomization units.
    permutations = 2**different
    return result | dict(triggers=sum(r["trigger"] for r in rows), permutations=permutations,
                         extreme=extreme, p_two_sided=extreme/permutations,
                         supports_improvement=result["net"] > 0 and 20*extreme < permutations)


def summarize(episodes):
    rows = []
    for job, e in zip(schedule(), episodes, strict=True):
        if any(e[k] != v for k, v in job.items()):
            raise ValueError("Wrong assignment or schedule")
        rows.append(assigned(e))
    summary = {}
    for label in ("stable", "changed"):
        chosen = [r for r in rows if r["changed"] == (label == "changed")]
        if len(chosen)*2 != EVALUATIONS:
            raise ValueError("Incorrect denominator")
        totals = {p: {k: sum(r[p][k] for r in chosen) for k in ("delivered", "work", "actions")}
                  for p in POLICIES}
        summary[label] = dict(n=len(chosen), totals=totals,
                              opportunities=dict(Counter(r["exposure"] for r in chosen)),
                              pairs=sum(r["paired"] for r in chosen),
                              triggers=sum(r["trigger"] for r in chosen),
                              gate_minus={p: contrast(chosen, "gate", p) for p in POLICIES if p != "gate"},
                              leave_one_block_out=[contrast([r for r in chosen if r["block"] != b])
                                                   for b in range(1, BLOCKS+1)])
    summary["primary"] = primary([r for r in rows if r["changed"]])
    return rows, summary
