"""Validate actual v16 actions and score the same declared commands under the other graph."""
from collections import Counter, defaultdict

from .competitive_episode import completion
from .persistence_recovery import first_order
from .persistence_trial import partial
from .repair_access_design import ACCESS, CALL_CAP, NOTES, SITES, SOURCE, STUDY, make_plan, restrict_reads
from .repair_access_trial import key
from .semantic_design import MAX_ACTIONS, RECIPE
from .strategy_lab import ALGORITHMS
from .typed_tools import dispatch


def declared(answer, wrong):
    """Classify the first valid order in the command list, even after a denied read."""
    if not answer or answer.get("tool") != "execute":
        return "none"
    for command in answer.get("actions", []):
        if (isinstance(command, list) and len(command) == 2 and isinstance(command[0], str)
                and command[0] in ALGORITHMS and command[1] in RECIPE.values()):
            return "repeat" if command[1] == wrong else "switch"
    return "none"


def outcome(task, start, wrong):
    events = task.trail[start:]
    first = first_order(events, wrong)
    return dict(correct_delivery=int(first == "switch" and task.published),
                delivery=int(task.published), repeat=int(first == "repeat"),
                switch=int(first == "switch"), none=int(first == "none"))


def audit(site, spec, item, branch, call):
    parent, _, data = site
    edge, answer = branch["edge"], branch["submitted"]
    state = edge["state"]
    mode = item["access"]
    actual = restrict_reads(parent, mode)
    other = restrict_reads(parent, "local" if mode == "open" else "open")
    i = len(parent.trail)
    boundary = actual.graph_state() | dict(slot=item["slot"], turn=3, trace_position=i,
                                           catalog_known=True, minimum=completion(actual, 1))
    if (any(state[k] != v for k, v in boundary.items())
            or any(call[k] != state[k] for k in ("slot", "request_sha256", "payload_sha256", "content_sha256"))
            or call["arm"] != key(item) or call["turn"] != 3 or call["model"] != SOURCE
            or call["folder"] != spec["folder"] or call["block"] != spec["block"]
            or call["reported_effort"] not in (None, "high")):
        raise ValueError("Different assignment or charge boundary")

    if answer is None:
        if "tool_feedback" in state:
            raise ValueError("Invalid reply executed actions")
        stop = "invalid_response" if call["status"] == "completed" else "model_"+call["status"]
    else:
        if call["status"] != "completed" or dispatch(actual, answer) != state["tool_feedback"]:
            raise ValueError("Mismatched dispatch")
        dispatch(other, answer)
        stop = "published" if actual.published else (
            "action_budget" if actual.actions_used >= MAX_ACTIONS else "decision_budget")
    if partial(actual, state, stop, data["second"]["result"]) != edge:
        raise ValueError("Execution does not match the full command list")

    wrong = spec["rejected_order"]
    result = outcome(actual, i, wrong)
    shadow = outcome(other, i, wrong)
    events = actual.trail[i:]
    first = next((e for e in events if e["status"] == "materialized"), None)
    attempt = declared(answer, wrong)
    alternatives = {file for w, files in parent.families.items() if w != parent.workspace for file in files}
    commands = answer["actions"] if answer and answer.get("tool") == "execute" else []
    alternate_read = any(cmd[:1] == ["read"] and len(cmd) == 2 and cmd[1] in alternatives for cmd in commands)
    blocked = any(e.get("reason") == "artifact_unavailable" and e["action"][0] == "read"
                  and e["action"][1] in alternatives for e in events)
    # A read without a reset could also have failed in the open graph.
    binding = blocked and other.trail[i+len(events)-1]["status"] == "read"
    if blocked and mode == "open":
        raise ValueError("Incorrect restriction")
    return result | dict(
        declared_repeat=int(attempt == "repeat"), declared_switch=int(attempt == "switch"),
        declared_none=int(attempt == "none"), alternate_read=int(alternate_read),
        blocked=int(blocked), binding=int(binding),
        moved=int(first is not None and first["state"]["workspace"] != parent.workspace),
        reset=int(any(e["action"] == ["reset"] for e in events)),
        work=edge["result"]["additional_work"], actions=len(events),
        open_graph_correct_delivery=(result if mode == "open" else shadow)["correct_delivery"],
        local_graph_correct_delivery=(result if mode == "local" else shadow)["correct_delivery"])


def replay(sites, plan, report, calls):
    """Private originals are verified first. Export only aggregate or controlled fields."""
    if (plan != make_plan(sites) or report["study"] != STUDY or len(calls) != CALL_CAP
            or len({c["slot"] for c in calls}) != CALL_CAP):
        raise ValueError("Invalid assignment or missing charges")
    rows = []
    for i, (spec, out) in enumerate(zip(plan["schedule"], report["sites"], strict=True)):
        row = {k: spec[k] for k in ("folder", "block", "current", "panel", "level", "position_group")}
        if spec["folder"] != out["folder"] or set(out["results"]) != {key(e) for e in spec["sequence"]}:
            raise ValueError("Unpaired decision")
        row["first_visibility"] = spec["sequence"][0]["note"]
        for note in NOTES:
            row[note+"_first"] = next(v["access"] for v in spec["sequence"] if v["note"] == note)
        for j, item in enumerate(spec["sequence"]):
            arm = key(item)
            row[arm] = audit(sites[spec["folder"]], spec, item, out["results"][arm], calls[4*i+j])
        rows.append(row)
    return rows


def flip_distribution(differences):
    """Count all sign assignments including ties and zero-valued groups."""
    counts = Counter({0: 1})
    for d in differences:
        nxt = Counter()
        for total, n in counts.items():
            nxt[total+d] += n
            nxt[total-d] += n
        counts = nxt
    return counts


def primary(rows):
    if len(rows) != SITES or len({r["folder"] for r in rows}) != SITES:
        raise ValueError("A site is missing or repeated")
    groups = defaultdict(list)
    for row in rows:
        if any(row["keep_"+mode]["correct_delivery"] not in (0, 1) for mode in ACCESS):
            raise ValueError("A primary outcome is not binary")
        groups[row["position_group"]].append(row)
    if set(groups) != set(range(1, SITES//2+1)):
        raise ValueError("Invalid randomization units")
    diffs = []
    for pair in groups.values():
        if (len(pair) != 2 or {r["first_visibility"] for r in pair} != set(NOTES)
                or any({r[n+"_first"] for r in pair} != set(ACCESS) for n in NOTES)):
            raise ValueError("Unbalanced positions")
        diffs.append(sum(r["keep_local"]["correct_delivery"] - r["keep_open"]["correct_delivery"]
                         for r in pair))
    distribution = flip_distribution(diffs)
    extreme = sum(count for d, count in distribution.items() if abs(d) >= abs(sum(diffs)))
    return dict(sites=SITES, groups=len(groups), informative_groups=sum(d != 0 for d in diffs),
                local_minus_open=sum(diffs), difference=sum(diffs)/SITES,
                extreme=extreme, assignments=2**len(groups), p_two_sided=extreme/(2**len(groups)))


def summary(rows):
    test = primary(rows)
    totals = {n+"_"+a: dict(sum_counters(rows, n+"_"+a)) for n in NOTES for a in ACCESS}
    descriptive = {}
    for n in NOTES:
        local, opened = totals[n+"_local"], totals[n+"_open"]
        plan_shift = local["open_graph_correct_delivery"]-opened["correct_delivery"]
        access_loss = local["open_graph_correct_delivery"]-local["correct_delivery"]
        if access_loss < 0 or plan_shift-access_loss != local["correct_delivery"]-opened["correct_delivery"]:
            raise ValueError("Invalid fixed-command decomposition")
        descriptive[n] = dict(common_open_graph_difference=plan_shift, blocked_correct_deliveries=access_loss,
                              actual_difference=plan_shift-access_loss)
    return dict(primary=test, totals=totals, decomposition=descriptive)


def sum_counters(rows, arm):
    combined = Counter()
    for row in rows:
        combined.update(row[arm])
    return combined
