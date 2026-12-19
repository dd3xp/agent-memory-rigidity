"""One voluntary lookup followed by independent decisions with exactly one or zero carriers."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import snapshot
from .competitive_tools import CompetitiveRequest
from .cross_model import save_same
from .post_catalog import Trial, eligibility
from .repair import decide, result
from .source_design import (
    ARMS, BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, SOURCE, STUDY, allowed_slots, open_design, prepare,
    slot, source_links,
)


def baseline(e):
    return e["continuations"]["bare"]["result"] if e["continuations"] else e["prefix"]


def exposure(bank, block, arm):
    if arm == "bare":
        return [], None
    kind, rule = arm.split("_")
    h = bank[block, rule]
    if kind == "trace":
        return h["facts"], None
    if kind == "note":
        return [], h["memory"]
    raise ValueError("Unknown carrier")


def check_offers(requests, bank, block):
    common = None
    if set(requests) != set(ARMS) or len({r.payload_sha256 for r in requests.values()}) != len(ARMS):
        raise ValueError("Expected five distinct independent payloads")
    for arm, req in requests.items():
        raw = json.loads(req.wire_bytes())
        packet = json.loads(raw["contents"][0]["parts"][0].pop("text"))
        facts, note = exposure(bank, block, arm)
        if (packet.pop("historical_facts") != facts or ("saved_experience" in packet) != (note is not None)
                or packet.pop("saved_experience", None) != note):
            raise ValueError("Wrong source or joint exposure")
        receipts = packet["actual_tool_receipts"]
        if (packet["decisions_left"] != 2 or "current_catalog" not in packet or len(receipts) != 1
                or receipts[0]["status"] != "catalog_inspected"):
            raise ValueError("Unqualified inspection")
        fingerprint = digest(canonical([raw, packet]))
        if common is not None and common != fingerprint:
            raise ValueError("Non-history content differs")
        common = fingerprint
    return common


class SourceTrial(Trial):
    def __init__(self, task, job, bank):
        super().__init__(task, {"facts": [], "memory": None}, job)
        self.bank = bank

    def request(self, task, arm, turn, state):
        facts, note = exposure(self.bank, self.job["block"], arm) if turn == 2 else ([], None)
        data = snapshot(task, facts, note, state.get("tool_feedback"), turn-1, None)
        return CompetitiveRequest(slot(self.job, arm, turn), SOURCE, data)

    def lock(self, adapter, checkpoint):
        if self.phase != "blind":
            raise ValueError("Duplicate inspection")
        self.phase = "selecting"
        state, stop = decide(self.task, self.initial, "prefix", adapter, self.calls)
        gate = eligibility(self.task, stop)
        order = [] if stop else ["bare"]
        if gate == "eligible":
            order = self.job["permutation"].copy()
        self.requests = {a: self.request(self.task, a, 2, state) for a in order}
        common = check_offers(self.requests, self.bank, self.job["block"]) if gate == "eligible" else None
        self.prefix = result(self.task, stop or "awaiting_second_decision")
        self.state = state
        self.gate = dict(first_slot=self.first, gate=gate, order=order, prefix_sha256=digest(canonical(self.prefix)),
                         prefix_calls=[state["slot"]], state_sha256=digest(canonical(self.task.graph_state())),
                         common_content_sha256=common, payloads={a: r.payload_sha256 for a, r in self.requests.items()})
        checkpoint(deepcopy(self.gate))
        self.phase = "locked"
        return self.gate

    def finish(self, adapter):
        if self.phase != "compared":
            raise ValueError("Finish all second decisions first")
        self.phase = "finishing"
        branches = {}
        for arm, (child, state, stop) in self.branches.items():
            states = [state]
            delivered, boundary = child.published, len(child.trail)
            if not stop:
                req = self.request(child, arm, 3, state)
                final, stop = decide(child, req, arm, adapter, self.calls)
                states.append(final)
            end = result(child, stop)
            end["trace"] = end["trace"][len(self.task.trail):]
            end["additional_work"] = end["charged_work"]-self.prefix["charged_work"]
            branches[arm] = dict(states=states, immediate=delivered, second_end=boundary,
                                 result=end, final_state=child.graph_state())
        if (digest(canonical(result(self.task, self.prefix["status"]))) != self.gate["prefix_sha256"]
                or digest(canonical(self.task.graph_state())) != self.gate["state_sha256"]):
            raise ValueError("Shared prefix mutated")
        self.phase = "finished"
        entry = self.job | dict(gate=self.gate, states=[self.state], prefix=self.prefix,
                                fork_state=self.task.graph_state(), continuations=branches)
        turns = {s["slot"]: s["turn"] for branch in branches.values() for s in branch["states"]}
        turns[self.state["slot"]] = 1
        return entry, [c | self.job | {"phase": "evaluation", "turn": turns[c["slot"]]} for c in self.calls]


def run(root, adapter, bank, *, workers=3, scripted=False):
    root = Path(root).resolve()
    links = source_links(bank, scripted=scripted)
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    held = {c["folder"]: c for c in design["evaluation"]}
    sha = digest((root/"cross-plan.json").read_bytes())
    save_same(root/"cross-started.json", {"plan_sha256": sha, "scripted": scripted})
    trials = [SourceTrial(instance(root, held[j["folder"]]), j, bank) for j in plan["schedule"]]
    blind = {}
    for t in trials:
        data = t.initial.content
        if (data["historical_facts"] or "saved_experience" in data or "current_catalog" in data
                or blind.setdefault(t.job["block"], t.initial.payload_sha256) != t.initial.payload_sha256):
            raise ValueError("Visible carrier or treatment in the blind decision")
    save_same(root/"source-exposure-qualified.json", {"blind_blocks": len(blind), "links": links})

    def lock(t):
        return t.lock(adapter, lambda g: save_same(root/f"gate-{t.first:04d}.json", g))

    def finish(t):
        entry, audit = t.finish(adapter)
        save_same(root/f"episode-{t.first:04d}.json", entry)
        return entry, audit

    with ThreadPoolExecutor(max_workers=workers) as pool:
        gates = list(pool.map(lock, trials))
        save_same(root/"inspection-gates.json", gates)
        count = sum(g["gate"] == "eligible" for g in gates)
        checks = {"identical_blind_blocks": len(blind), "five_way_comparisons": count,
                  "non_history_differences": 0, "old_sources": len(links)}
        save_same(root/"current-exposure-qualified.json", checks)
        list(pool.map(lambda t: t.compare(adapter), trials))
        outputs = list(pool.map(finish, trials))

    episodes = [e for e, _ in outputs]
    audit = sorted((c for _, calls in outputs for c in calls), key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Repeated response or slot")
    if any(any(c[k] != v for k, v in owners[c["slot"]].items()) for c in audit):
        raise ValueError("Different decision ownership")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if (len(episodes) != EVALUATIONS or len(audit) > CALL_CAP or scripted and physical
            or links != source_links(bank, scripted=scripted)):
        raise ValueError("Budget, assignment or source mismatch")
    return dict(study=STUDY, mode="scripted" if scripted else "model", blocks=BLOCKS, cohorts=COHORTS,
                plan_sha256=sha, design_sha256=plan["design_sha256"], learning_tasks=0, memory_writes=0,
                evaluation_tasks=EVALUATIONS, decision_ceiling=CALL_CAP, source_links=links,
                decision_calls=len(audit), physical_model_requests=physical, exposure_checks=checks,
                eligible_states=count, episodes=episodes, usage=usage_summary(audit)), audit
