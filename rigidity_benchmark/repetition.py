"""Native release study with two isolated histories per matched block."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_episode import execute, learn, snapshot
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .repetition_design import (
    ARMS, BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, MENUS, SOURCE, STUDY, WORLDS,
    allowed_slots, identity, instance, open_design, prepare,
)


def exposure_checks(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = row["cohort"], row["arm"]
        cell = row["world"], row["panel"], row["level"]
        if cell in groups[key] or row["reader_model"] != SOURCE or row["probe"] != "natural":
            raise ValueError("Repeated or unregistered condition")
        groups[key][cell] = (row["initial_content_sha256"], row["initial_request_sha256"])
    expected = {(w, p, n) for w in WORLDS for p, n in MENUS}
    if set(groups) != {(h, arm) for h in range(1, COHORTS + 1) for arm in ARMS}:
        raise ValueError("Incomplete exposure groups")
    for cells in groups.values():
        if set(cells) != expected or len(set(cells.values())) != 1:
            raise ValueError("Missing cell or pre-catalog signal of current prices or rule")
    return {"wire_groups": len(groups), "content_groups": len(groups), "assignments": len(rows)}


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    held = {identity(c): c for c in design["evaluation"]}
    plan_sha = digest((root / "cross-plan.json").read_bytes())
    save_same(root / "cross-started.json", {"plan_sha256": plan_sha, "scripted": scripted})

    def acquire(h):
        tasks = [instance(root, c) for c in design["learning"] if c["cohort"] == h]
        history = learn(h, tasks, adapter)
        save_same(root / f"private-history-{h}.json", history)
        return history

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, range(1, COHORTS + 1)))
    source = {h["cohort"]: h for h in histories}

    def inputs(job):
        history = source[job["cohort"]]
        note = history["memory"] if job["arm"] == "procedure" else None
        return instance(root, held[identity(job)]), history, note

    def preview(job):
        task, history, note = inputs(job)
        data = snapshot(task, history["facts"], note, None, 0, None)
        req = CompetitiveRequest(f'formal-{job["first_slot"]:04d}', SOURCE, data)
        return job | {"initial_request_sha256": req.sha256, "initial_content_sha256": req.content_sha256}

    checks = exposure_checks([preview(j) for j in plan["schedule"]])
    save_same(root / "source-exposure-qualified.json", checks | {"new_evaluation_model_calls": 0})

    def evaluate(job):
        task, history, note = inputs(job)
        episode, calls = execute(task, history["facts"], note, SOURCE, job["first_slot"], adapter)
        entry = job | episode | {
            "memory_exposed": note is not None, "memory_sha256": digest(canonical(note)),
            "historical_facts_sha256": history["facts_sha256"], "anchor": task.case["anchor"],
            "catalog_sha256": task.case["catalog"]["sha256"],
        }
        save_same(root / f'episode-{job["first_slot"]:04d}.json', entry)
        return entry, [c | job | {"phase": "evaluation"} for c in calls]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(evaluate, plan["schedule"]))
    episodes = [entry for entry, _ in outputs]
    if exposure_checks(episodes) != checks:
        raise ValueError("Exposure mismatch after execution")
    calls = [c for h in histories for c in h["audit"]] + [c for _, log in outputs for c in log]
    audit = sorted(calls, key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Reused response or decision")
    if any(any(c[k] != v for k, v in owners[c["slot"]].items()) for c in audit):
        raise ValueError("Unregistered decision")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes) != EVALUATIONS or (scripted and physical):
        raise ValueError("Incomplete assignment or live traffic in a scripted run")
    return {
        "study": STUDY, "mode": "scripted" if scripted else "model", "blocks": BLOCKS, "cohorts": COHORTS,
        "plan_sha256": plan_sha, "design_sha256": plan["design_sha256"], "learning_tasks": 2 * COHORTS,
        "memory_writes": COHORTS, "evaluation_tasks": len(episodes), "decision_ceiling": CALL_CAP,
        "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks,
        "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
        "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                           for p in ("learning", "memory", "evaluation")},
    }, audit
