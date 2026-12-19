"""One shared voluntary first decision. Offer a note in exactly one post-catalog call."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import identity, instance
from .competitive_episode import learn, snapshot
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .post_catalog_design import (
    CALL_CAP, COHORTS, EVALUATIONS, SOURCE, STUDY, allowed_slots, open_design, prepare,
)
from .repair import baseline, decide, result
from .semantic_design import MAX_ACTIONS


def eligibility(task, terminal):
    if terminal:
        return terminal
    if task.catalog is None:
        return "no_inspection"
    events = task.trail
    state = task.graph_state()
    if (len(events) != 1 or events[0]["action"] != ["inspect_catalog"]
            or events[0]["status"] != "catalog_inspected" or task.workspace is not None
            or state["candidate"] != "none" or state["actions_remaining"] != MAX_ACTIONS - 1):
        raise ValueError("Not an isolated first inspection")
    return "eligible"


def make_request(task, history, start, turn, arm, feedback=None):
    """Public turns start at one. A branch owns its two slots even if it finishes early."""
    if turn == 1 and arm == "prefix":
        offset = 0
    elif turn in (2, 3) and arm in ("facts", "procedure"):
        offset = 2 * turn - 3 + int(arm == "procedure")
    else:
        raise ValueError("Unexpected decision")
    note = history["memory"] if turn == 2 and arm == "procedure" else None
    content = snapshot(task, history["facts"], note, feedback, turn - 1, None)
    if turn != 2 and "saved_experience" in content:
        raise ValueError("Note outside the assigned decision")
    return CompetitiveRequest(f"formal-{start + offset:04d}", SOURCE, content)


def check_pair(requests, note):
    def decoded(req):
        body = json.loads(req.wire_bytes())
        data = json.loads(body["contents"][0]["parts"][0].pop("text"))
        return body, data

    base, facts = decoded(requests["facts"])
    treatment, added = decoded(requests["procedure"])
    events = facts["actual_tool_receipts"]
    if (base != treatment or ("saved_experience" in added) != (note is not None)
            or added.pop("saved_experience", None) != note or "saved_experience" in facts
            or added != facts or facts["decisions_left"] != 2 or "current_catalog" not in facts
            or len(events) != 1 or events[0]["status"] != "catalog_inspected"):
        raise ValueError("Unmatched post-catalog offers")
    return digest(canonical(facts))


class Trial:
    """One assignment. Barriers between methods keep selection independent of branch outcomes."""

    def __init__(self, task, history, job):
        self.task, self.history, self.job = task, history, job
        self.first = job["first_slot"]
        self.initial = make_request(task, history, self.first, 1, "prefix")
        self.calls = []
        self.branches = {}
        self.phase = "blind"

    def lock(self, adapter, checkpoint):
        if self.phase != "blind":
            raise ValueError("Duplicate first decision")
        self.phase = "selecting"
        state, stop = decide(self.task, self.initial, "prefix", adapter, self.calls)
        gate = eligibility(self.task, stop)
        arms = [] if stop else ["facts"]
        if gate == "eligible":
            arms = ["procedure", "facts"] if self.job["note_first"] else ["facts", "procedure"]
        self.requests = {a: make_request(self.task, self.history, self.first, 2, a, state.get("tool_feedback"))
                         for a in arms}
        common = check_pair(self.requests, self.history["memory"]) if gate == "eligible" else None
        self.prefix = result(self.task, stop or "awaiting_second_decision")
        self.state = state
        self.gate = {
            "first_slot": self.first, "gate": gate, "order": arms,
            "prefix_sha256": digest(canonical(self.prefix)), "prefix_calls": [state["slot"]],
            "state_sha256": digest(canonical(self.task.graph_state())), "common_content_sha256": common,
            "payloads": {a: req.payload_sha256 for a, req in self.requests.items()},
        }
        checkpoint(deepcopy(self.gate))
        self.phase = "locked"
        return self.gate

    def compare(self, adapter):
        if self.phase != "locked":
            raise ValueError("A committed first decision is required")
        self.phase = "comparing"
        for arm in self.gate["order"]:
            clone = deepcopy(self.task)
            req = self.requests[arm]
            if req.payload_sha256 != self.gate["payloads"][arm]:
                raise ValueError("Payload changed after checkpoint")
            state, terminal = decide(clone, req, arm, adapter, self.calls)
            self.branches[arm] = (clone, state, terminal)
        self.phase = "compared"

    def finish(self, adapter):
        if self.phase != "compared":
            raise ValueError("Finish the immediate comparison first")
        self.phase = "finishing"
        continuations = {}
        for arm, (clone, state, terminal) in self.branches.items():
            states = [state]
            immediate = clone.published
            boundary = len(clone.trail)
            if not terminal:
                req = make_request(clone, self.history, self.first, 3, arm, state.get("tool_feedback"))
                final, terminal = decide(clone, req, arm, adapter, self.calls)
                states.append(final)
            end = result(clone, terminal)
            end["trace"] = end["trace"][len(self.task.trail):]
            end["additional_work"] = end["charged_work"] - self.prefix["charged_work"]
            continuations[arm] = {"states": states, "immediate": immediate, "second_end": boundary,
                                  "result": end, "final_state": clone.graph_state()}
        if (digest(canonical(result(self.task, self.prefix["status"]))) != self.gate["prefix_sha256"]
                or digest(canonical(self.task.graph_state())) != self.gate["state_sha256"]):
            raise ValueError("A branch mutated the shared state")
        self.phase = "finished"
        row = self.job | {"gate": self.gate, "states": [self.state], "prefix": self.prefix,
                          "fork_state": self.task.graph_state(), "continuations": continuations,
                          "memory_available": self.history["memory"] is not None,
                          "memory_sha256": self.history["memory_sha256"],
                          "historical_facts_sha256": self.history["facts_sha256"]}
        return row, [c | self.job | {"phase": "evaluation"} for c in self.calls]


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

    def lock(trial):
        return trial.lock(adapter, lambda value: save_same(root / f"gate-{trial.first:04d}.json", value))

    def finish(trial):
        entry, records = trial.finish(adapter)
        save_same(root / f"episode-{trial.first:04d}.json", entry)
        return entry, records

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, range(1, COHORTS + 1)))
        trials = [Trial(instance(root, held[identity(j)]), histories[j["cohort"] - 1], j) for j in plan["schedule"]]
        initial = {}
        for t in trials:
            if initial.setdefault(t.job["cohort"], t.initial.payload_sha256) != t.initial.payload_sha256:
                raise ValueError("Exposure differs before inspection")
        checks = {"histories": len(initial), "assignments": len(trials), "pre_catalog_differences": 0}
        save_same(root / "source-exposure-qualified.json", checks)
        locks = list(pool.map(lock, trials))
        save_same(root / "inspection-gates.json", locks)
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
        "study": STUDY, "mode": "scripted" if scripted else "model", "cohorts": COHORTS,
        "plan_sha256": plan_sha, "design_sha256": plan["design_sha256"], "learning_tasks": 2 * COHORTS,
        "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS, "decision_ceiling": CALL_CAP,
        "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks,
        "eligible_pairs": sum(e["gate"]["gate"] == "eligible" for e in episodes),
        "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
        "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                           for p in ("learning", "memory", "evaluation")},
    }, audit
