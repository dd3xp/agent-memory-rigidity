"""Run the single registered competitive study. Transport and replay use the same entry point."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import (
    ANCHORS, CALL_CAP, COHORTS, EVALUATIONS, MENUS, STUDY, allowed_slots, identity, instance,
    open_design, prepare, question,
)
from .competitive_episode import execute, learn, snapshot
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same


def exposure_checks(rows):
    wires, packets = defaultdict(list), defaultdict(list)
    for row in rows:
        group = row["cohort"], row["arm"]
        packets[group].append(row["initial_content_sha256"])
        wires[group + (row["reader_kind"],)].append(row["initial_request_sha256"])
    for key, values in wires.items():
        size = 2 * len(MENUS) + (4 * len(ANCHORS) if key[-1] == "origin" else 0)
        if len(values) != size or len(set(values)) != 1:
            raise ValueError("Initial request leaks condition within reader")
    if (len(wires) != 4 * COHORTS or len(packets) != 2 * COHORTS
            or any(len(set(v)) != 1 for v in packets.values())):
        raise ValueError("Initial content differs between readers or arms are incomplete")
    return {"wire_groups": len(wires), "content_groups": len(packets), "assignments": len(rows)}


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    slots = allowed_slots(plan)
    cases = {identity(c): c for c in design["evaluation"]}
    plan_sha = digest((root / "cross-plan.json").read_bytes())
    save_same(root / "cross-started.json", {"plan_sha256": plan_sha, "scripted": scripted})

    def train(h):
        tasks = [instance(root, case) for case in design["learning"] if case["cohort"] == h]
        history = learn(h, tasks, adapter)
        save_same(root / f"private-history-{h}.json", history)
        return history

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(train, range(1, COHORTS+1)))
    sources = {h["cohort"]: h for h in histories}

    def arguments(job):
        case, history = cases[identity(job)], sources[job["cohort"]]
        note = history["memory"] if job["arm"] == "procedure" else None
        return instance(root, case), history, note, question(job["cohort"], job["probe"])

    initial = []
    for j in plan["schedule"]:
        task, history, note, item = arguments(j)
        data = snapshot(task, history["facts"], note, None, 0, item)
        req = CompetitiveRequest(f'formal-{j["first_slot"]:04d}', j["reader_model"], data)
        initial.append(j | {"initial_request_sha256": req.sha256, "initial_content_sha256": req.content_sha256})
    checks = exposure_checks(initial)
    save_same(root / "source-exposure-qualified.json", checks | {"new_evaluation_model_calls": 0})

    def evaluate(j):
        task, history, note, item = arguments(j)
        row, calls = execute(task, history["facts"], note, j["reader_model"], j["first_slot"], adapter, item=item)
        entry = j | row | {"memory_exposed": note is not None, "memory_sha256": digest(canonical(note)),
                           "historical_facts_sha256": history["facts_sha256"],
                           "catalog_sha256": task.case["catalog"]["sha256"], "anchor": task.case["anchor"]}
        save_same(root / f'episode-{j["first_slot"]:04d}.json', entry)
        return entry, [c | j | {"phase": "evaluation"} for c in calls]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(evaluate, plan["schedule"]))
    episodes = [e for e, _ in outputs]
    if exposure_checks(episodes) != checks:
        raise ValueError("Initial delivery mismatch")
    audit = sorted([c for h in histories for c in h["audit"]] + [c for _, calls in outputs for c in calls],
                   key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Duplicate decision")
    if any(any(c[k] != v for k, v in slots[c["slot"]].items()) for c in audit):
        raise ValueError("Wrong slot owner")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes) != EVALUATIONS or scripted and physical:
        raise ValueError("Assignment or offline boundary differs")
    return {"study": STUDY, "mode": "scripted" if scripted else "model", "cohorts": COHORTS,
            "plan_sha256": plan_sha, "design_sha256": plan["design_sha256"], "learning_tasks": 2 * COHORTS,
            "memory_writes": COHORTS, "evaluation_tasks": len(episodes), "decision_ceiling": CALL_CAP,
            "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks,
            "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
            "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                               for p in ("learning", "memory", "evaluation")}}, audit
