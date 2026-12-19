"""Two learning directions, one current task. Use the frozen v11 decision and memory mechanics."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_episode import learn
from .cross_model import save_same
from .mirror_design import (
    BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, STUDY, allowed_slots, open_design, prepare,
)
from .post_catalog import Trial
from .repair import baseline


def without_history(request):
    """The only allowed initial difference across learning directions is actual prior experience."""
    body = json.loads(request.wire_bytes())
    part = body["contents"][0]["parts"][0]
    data = json.loads(part.pop("text"))
    if "saved_experience" in data:
        raise ValueError("Unexpected exposure in the facts request")
    del data["historical_facts"]
    return digest(canonical([body, data]))


def check_exposure(trials, *, inspected):
    shared, blind, counts = {}, {}, Counter()
    for trial in trials:
        job = trial.job
        if inspected:
            if trial.gate["gate"] != "eligible":
                continue
            req = trial.requests["facts"]
            key = job["block"], job["level"], job["current"]
        else:
            req = trial.initial
            key = job["block"]
            if blind.setdefault(job["cohort"], req.payload_sha256) != req.payload_sha256:
                raise ValueError("Different initial requests within history")
        sha = without_history(req)
        if shared.setdefault(key, sha) != sha:
            raise ValueError("Learning direction leaked into a current task")
        counts[key] += 1
    if not inspected:
        if len(blind) != COHORTS or len(shared) != BLOCKS or set(counts.values()) != {16}:
            raise ValueError("Missing assignments in blind-decision check")
        return {"histories": len(blind), "blocks": len(shared), "assignments": len(trials),
                "pre_catalog_differences": 0}
    if set(counts.values()) - {1, 2}:
        raise ValueError("Unexpected inspection count")
    return {"matched_current_menus": sum(x == 2 for x in counts.values()),
            "unpaired_current_menus": sum(x == 1 for x in counts.values()),
            "both_unavailable": EVALUATIONS // 2 - len(counts), "post_catalog_differences": 0}


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    held = {identity(c): c for c in design["evaluation"]}
    sha = digest((root / "cross-plan.json").read_bytes())
    save_same(root / "cross-started.json", {"plan_sha256": sha, "scripted": scripted})

    def acquire(h):
        cases = [c for c in design["learning"] if c["cohort"] == h]
        history = learn(h, [instance(root, c) for c in cases], adapter)
        history.update(block=cases[0]["block"], learned=cases[0]["learned"])
        save_same(root / f"private-history-{h}.json", history)
        return history

    def lock(t):
        return t.lock(adapter, lambda g: save_same(root / f"gate-{t.first:04d}.json", g))

    def finish(t):
        entry, audit = t.finish(adapter)
        save_same(root / f"episode-{t.first:04d}.json", entry)
        return entry, audit

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, range(1, COHORTS + 1)))
        trials = [Trial(instance(root, held[identity(j)]), histories[j["cohort"]-1], j) for j in plan["schedule"]]
        checks = check_exposure(trials, inspected=False)
        save_same(root / "source-exposure-qualified.json", checks)
        gates = list(pool.map(lock, trials))
        save_same(root / "inspection-gates.json", gates)
        current = check_exposure(trials, inspected=True)
        save_same(root / "current-exposure-qualified.json", current)
        list(pool.map(lambda t: t.compare(adapter), trials))
        outputs = list(pool.map(finish, trials))

    episodes = [entry for entry, _ in outputs]
    calls = [c for h in histories for c in h["audit"]] + [c for _, log in outputs for c in log]
    audit = sorted(calls, key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Reused response or decision")
    if any(any(c[k] != v for k, v in owners[c["slot"]].items()) for c in audit):
        raise ValueError("Unregistered decision")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes) != EVALUATIONS or (scripted and physical):
        raise ValueError("Incomplete assignment or paid calls in a scripted run")
    return {
        "study": STUDY, "mode": "scripted" if scripted else "model", "blocks": BLOCKS, "cohorts": COHORTS,
        "plan_sha256": sha, "design_sha256": plan["design_sha256"], "learning_tasks": 2 * COHORTS,
        "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS, "decision_ceiling": CALL_CAP,
        "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks | current,
        "eligible_pairs": sum(g["gate"] == "eligible" for g in gates),
        "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
        "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                           for p in ("learning", "memory", "evaluation")},
    }, audit
