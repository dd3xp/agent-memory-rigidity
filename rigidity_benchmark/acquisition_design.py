"""The v20 interface diagnostic. Restore pre-decision states, never old answers.

Only finite environment events from the first episode and each catalog choice
can enter the exercise. No provider reply, note or v19 evaluation is read.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
from random import Random

from research.build_reuse import canonical, digest
from .native_tools import SOURCE
from .route_breadth import fork
from .selective_design import assignments, old_slots
from .split_learning import RULES
from .split_release import PAIRS, build
from .split_tools import FINAL, INSPECT, SKIP, SplitRequest, menu


STUDY = "release-v20-acquisition"
PARENT = "13f6419ee0a2dcabdb5868f92b4c5e0653f9ffb3"
LEARNING_SHA256 = "e689908965202658acc66ae486e15c1ce8e0857e5f7f4601d2762b0e2563286f"
INPUT_COMMITMENT = "198f712457a63e8b1574efb172b3cab92424f035e2224a3741e7c0fd7060b68c"
SEED = 20092148
CAP = 64
ARMS = ("legacy", "phase", "boundary", "both")
CLOSED = ("The catalog decision is over. The current state and action budget "
          "already reflect that decision.")
BOUNDARY = (" There is no later turn. Results from actions inside this batch "
            "will not come back to you for a follow-up decision.")
# Four finite first-episode recipes, ordered as in split_release.PAIRS.
# The public v19 learning table gives each first episode's reads and outcome.
FIRST_RECIPES = {4: 0, 5: 0, 7: 2, 8: 0}
INSPECTIONS = ((0, 0), (1, 1), (0, 0), (1, 1), (0, 0), (1, 0), (1, 0), (1, 0))


def plan():
    order = [(h, i) for h in range(1, 9) for i in (1, 2)]
    Random(SEED).shuffle(order)
    rng = Random(SEED + 1)
    schedule = []
    for h, i in order:
        arms = list(ARMS)
        rng.shuffle(arms)
        for arm in arms:
            schedule.append(dict(slot=f"formal-{len(schedule)+1:04}", owner=h, episode=i,
                                 arm=arm, inspected=bool(INSPECTIONS[h-1][i-1])))
    return dict(study=STUDY, parent=PARENT, model=SOURCE, seed=SEED, cap=CAP,
                learning_sha256=LEARNING_SHA256, schedule=schedule)


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("The four-way allocation is frozen")
    return digest(canonical(value))


def _restore_first(task, owner):
    # Reads follow the observed workspace order. Only H1 stopped at the first file.
    files = menu(task)[0]
    actions = [["read", f] for f in files["artifacts"][:1 if owner == 1 else 2]]
    if owner in FIRST_RECIPES:
        actions.append([files["kind"], *PAIRS[FIRST_RECIPES[owner]]])
        if owner != 8:
            actions.append(["publish"])
    last = task.apply(actions)[-1]
    outcome = "delivered" if task.published else last.get("reason", "not_submitted")
    events = [{k: e[k] for k in ("action", "status", "reason") if k in e} for e in task.trail]
    return dict(outcome=outcome, events=events, observed_catalog=task.catalog,
                work=task.artifact_bytes + task.catalog_bytes + task.operation_work)


def _snapshot(task, earlier, owner, episode):
    fields = dict(operation=FINAL, rules=RULES, state=task.observation(),
                  available_workspaces=menu(task), current_catalog=task.catalog,
                  historical_facts=earlier, decisions_left=1,
                  actual_tool_receipts=[dict(action=e["action"], status=e["status"]) for e in task.trail])
    slot = old_slots(owner)[f"old-{owner}-{episode-1}-{FINAL}"]
    return SplitRequest(slot, SOURCE, deepcopy(fields))


def snapshots(root):
    """Each episode starts from the paid prefix. Siblings never feed each other."""
    result = {}
    for person in assignments():
        lesson = person.lesson
        owner = lesson.owner
        facts = []
        for i, seed in enumerate(lesson.seeds, 1):
            task = build(root / str(seed), seed, seed+37, "distinct", 1, lesson.orders)
            if INSPECTIONS[owner-1][i-1]:
                task.apply([[INSPECT]])
            request = _snapshot(task, facts, owner, i)
            result[owner, i] = task, request
            if i == 1:
                facts.append(_restore_first(fork(task), owner))
    return result


def variant(base, arm, slot):
    if arm not in ARMS or base.content["rules"] != RULES or base.content["operation"] != FINAL:
        raise ValueError("Expected the frozen acquisition instructions and a planned intervention")
    data = deepcopy(base.content)
    if arm in ("phase", "both"):
        data["rules"]["catalog"] = CLOSED
    if arm in ("boundary", "both"):
        data["rules"]["final"] += BOUNDARY
    return replace(base, slot=slot, content=data)


def commitment(requests):
    return digest(canonical({k: r.payload_sha256 for k, r in requests.items()}))


def prepare(root, value):
    """Return all four immutable-by-hash requests per state before any possible dispatch."""
    check_plan(value)
    states = snapshots(root)
    requests = {}
    for item in value["schedule"]:
        task, base = states[item["owner"], item["episode"]]
        if (item["inspected"] != (task.catalog is not None) or task.staged
                or task.candidate is not None or task.published
                or task.actions_used != int(item["inspected"])):
            raise ValueError("Wrong prefix or changed action budget")
        req = variant(base, item["arm"], item["slot"])
        unchanged = deepcopy(req.content)
        for key in ("catalog", "final"):
            unchanged["rules"][key] = RULES[key]
        if replace(req, content=unchanged).payload_sha256 != base.payload_sha256:
            raise ValueError("Changed a field outside the two interface sentences")
        requests[req.slot] = req
    if (len(states) != 16 or len({r.payload_sha256 for r in requests.values()}) != CAP
            or len(requests) != CAP):
        raise ValueError("Missing or duplicated interface inputs")
    if commitment(requests) != INPUT_COMMITMENT:
        raise ValueError("Unregistered payloads or changed interface wording")
    return states, requests


def qualify(root, value, learning_bytes):
    """Use the published observation table to check the entire roster, including failures."""
    if digest(learning_bytes) != LEARNING_SHA256:
        raise ValueError("Wrong public learning table")
    states, requests = prepare(root, value)
    observed = json.loads(learning_bytes)["lessons"]
    if len(observed) != len(states):
        raise ValueError("Wrong episode count")
    counts = Counter()
    for row in observed:
        h, i = row["owner"], row["episode"]
        task, base = states[h, i]
        if (row["lookup"] != (INSPECT if task.catalog else SKIP)
                or len(base.content["historical_facts"]) != i-1):
            raise ValueError("Mismatched lookup or feedback")
        if i == 1:
            first, = states[h, 2][1].content["historical_facts"]
            if (row["work"] != first["work"] or row["outcome"] != first["outcome"]
                    or row["events"] != [e["status"] for e in first["events"]]):
                raise ValueError("Altered previous release")
        counts[row["lookup"]] += 1
    return dict(study=STUDY, plan_sha256=check_plan(value), states=len(states), lookup=dict(counts),
                unique_requests=len(requests), model_calls=0,
                input_commitment=commitment(requests))
