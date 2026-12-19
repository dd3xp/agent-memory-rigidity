"""Acquire independent notes and fork twice at actual, observable decision boundaries."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import learn
from .cross_model import save_same
from .native_tools import SOURCE
from .persistence_design import (
    ARMS, BLOCKS, CALL_CAP, COHORTS, EVALUATIONS, LAST, STUDY, open_design, request, schedule, slot,
)
from .persistence_recovery import _without_note, lock_pair
from .post_catalog import eligibility
from .repair import decide, result
from .typed_tools import dispatch


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP or plan["schedule"] != schedule():
        raise ValueError("Unregistered execution")
    owners = {f"formal-{i:04d}": dict(model=SOURCE, cohort=(i-1)//7+1, phase="learning" if i % 7 else "memory")
              for i in range(1, COHORTS*7+1)}
    for j in plan["schedule"]:
        label = dict(model=SOURCE, phase="evaluation", block=j["block"])
        if j["blind_fallback"]:
            owners[slot(j, 1)] = label | dict(turn=1, arm="prefix")
        for turn, arms in ((2, ARMS), (3, ("bare", "aligned", *LAST))):
            for arm in arms:
                owners[slot(j, turn, arm)] = label | dict(turn=turn, arm=arm, folder=j["folder"])
    if set(owners) != {f"formal-{i:04d}" for i in range(1, CALL_CAP+1)}:
        raise ValueError("Missing or reused decision slot")
    return owners


def source(job, arm):
    return job["current"] if arm == "aligned" else ("B" if job["current"] == "A" else "A")


def partial(task, state, stop, previous=None):
    outcome = result(task, stop or "awaiting_decision")
    offset = previous["actions"] if previous else 0
    if offset != state["trace_position"] or len(task.trail) != outcome["actions"]:
        raise ValueError("Inconsistent boundary")
    outcome["trace"] = outcome["trace"][offset:]
    outcome["additional_work"] = outcome["charged_work"] - (previous["charged_work"] if previous else 0)
    return dict(state=state, stop=stop, result=outcome, final_state=task.graph_state())


def select(task, job, adapter):
    if not job["blind_fallback"]:
        raise ValueError("One prefix owner per block")
    calls = []
    state, stop = decide(task, request(task, job, 1), "prefix", adapter, calls)
    return dict(block=job["block"], owner=job["folder"], gate=eligibility(task, stop),
                **partial(task, state, stop)), calls[0]


class Trial:
    """A shared first action receives each world's own feedback, never another world's receipt."""

    def __init__(self, job, task):
        self.job = job
        self.task = task
        self.calls = []
        self.offers = {}
        self.seconds = {}
        self.phase = "blind"

    def expose(self, selection, bank):
        if self.phase != "blind" or self.job["block"] != selection["block"]:
            raise ValueError("Wrong or repeated blind selection")
        self.phase = "offered"
        check = selection["state"]
        exposed = selection["gate"] == "eligible"
        self.prefix = None
        self.gate = dict(folder=self.job["folder"], source=selection["gate"], used=False,
                         missing=[], order=[], payloads={}, shared_sha256=None)
        if not exposed and not self.job["blind_fallback"]:
            return self.gate
        if self.job["blind_fallback"]:
            if self.job["folder"] != selection["owner"]:
                raise ValueError("Wrong fallback release")
            self.prefix = {k: selection[k] for k in ("result", "stop", "state", "final_state")}
        else:
            if request(self.task, self.job, 1).payload_sha256 != check["payload_sha256"]:
                raise ValueError("Unmatched prefix")
            feedback = dispatch(self.task, dict(tool="inspect_catalog"))
            if feedback != check["tool_feedback"] or eligibility(self.task, None) != "eligible":
                raise ValueError("Cannot transport the common voluntary inspection")
            self.prefix = partial(self.task, deepcopy(check), None)
        self.gate.update(used=True, prefix_sha256=digest(canonical(self.prefix)))
        if self.prefix["stop"]:
            return self.gate
        common = set()
        for arm in self.job["permutation"] if exposed else ["bare"]:
            note = None
            if arm != "bare":
                note = bank[self.job["block"], source(self.job, arm)]
                if not note:
                    self.gate["missing"].append(arm)
                    continue
            req = request(self.task, self.job, 2, arm, note=note, feedback=check.get("tool_feedback"))
            common.add(digest(_without_note(req, note)))
            self.gate["payloads"][arm] = req.payload_sha256
            self.gate["order"].append(arm)
            self.offers[arm] = req, note
        if len(common) != 1:
            raise ValueError("Different current inputs across notes")
        self.gate["shared_sha256"] = common.pop()
        return self.gate

    def compare(self, adapter):
        if self.phase != "offered":
            raise ValueError("Wrong second decision boundary")
        self.phase = "compared"
        gate = dict(folder=self.job["folder"], reason="no_opportunity", pair=None, payloads={})
        if "outdated" in self.gate["missing"]:
            gate["reason"] = "no_note"
        for arm, (req, note) in self.offers.items():
            task = deepcopy(self.task)
            state, stop = decide(task, req, arm, adapter, self.calls)
            row = partial(task, state, stop, self.prefix["result"])
            pair = None
            if arm == "outdated":
                reason, pair = lock_pair(task, self.job, [self.prefix["state"], state], stop,
                                         req, outdated_note=note)
                gate.update(reason=reason, pair=pair.checkpoint() if pair else None,
                            parent_sha256=digest(canonical(row)))
            requests = {}
            if pair:
                requests.update(zip(pair.order, pair.requests, strict=True))
            elif not stop:
                last = "withdraw" if arm == "outdated" else arm
                requests[last] = request(task, self.job, 3, last, feedback=state.get("tool_feedback"))
                _without_note(requests[last], None)
            gate["payloads"].update({k: r.payload_sha256 for k, r in requests.items()})
            self.seconds[arm] = task, row, requests
        self.recovery = gate
        return gate

    def finish(self, adapter):
        if self.phase != "compared":
            raise ValueError("Wrong final decision boundary")
        self.phase = "finished"
        branches = {}
        for arm, (parent, second, requests) in self.seconds.items():
            finals = {}
            for name, req in requests.items():
                if req.payload_sha256 != self.recovery["payloads"][name]:
                    raise ValueError("Changed request after checkpoint")
                child = deepcopy(parent)
                state, stop = decide(child, req, name, adapter, self.calls)
                finals[name] = partial(child, state, stop or "decision_budget", second["result"])
            if partial(parent, second["state"], second["stop"], self.prefix["result"]) != second:
                raise ValueError("Shared rejection mutated")
            branches[arm] = dict(second=second, finals=finals)
        if self.prefix and digest(canonical(self.prefix)) != self.gate["prefix_sha256"]:
            raise ValueError("Shared prefix mutated")
        return self.job | dict(prefix=self.prefix, inspection=self.gate, recovery=self.recovery,
                               branches=branches), self.calls


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    sha = digest((root/"cross-plan.json").read_bytes())
    save_same(root/"cross-started.json", dict(plan_sha256=sha, scripted=scripted))
    held = {c["folder"]: c for c in design["evaluation"]}
    trials = [Trial(j, instance(root, held[j["folder"]])) for j in plan["schedule"]]
    starters = [t for t in trials if t.job["blind_fallback"]]

    def acquire(h):
        cases = [c for c in design["learning"] if c["cohort"] == h]
        history = learn(h, [instance(root, c) for c in cases], adapter)
        history.update(block=cases[0]["block"], learned=cases[0]["learned"])
        save_same(root/f"private-history-{h}.json", history)
        return history

    def probe(t):
        selection, log = select(t.task, t.job, adapter)
        save_same(root/f"blind-{selection['block']}.json", selection)
        return selection, log

    def compare(t):
        gate = t.compare(adapter)
        save_same(root/f"gate-{t.job['second_start']:04d}.json", gate)
        return gate

    def finish(t):
        episode, calls = t.finish(adapter)
        save_same(root/f"episode-{t.job['second_start']:04d}.json", episode)
        return episode, calls

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, range(1, COHORTS+1)))
        bank = {(h["block"], h["learned"]): h["memory"] for h in histories}
        if len(bank) != COHORTS or len(starters) != BLOCKS:
            raise ValueError("Missing learning direction or prefix")
        starts = list(pool.map(probe, starters))
        selected = {s["block"]: s for s, _ in starts}
        gates = [t.expose(selected[t.job["block"]], bank) for t in trials]
        save_same(root/"inspection-gates.json", gates)
        checkpoints = list(pool.map(compare, trials))
        save_same(root/"recovery-gates.json", checkpoints)
        outputs = list(pool.map(finish, trials))

    episodes = [e for e, _ in outputs]
    calls = ([c for h in histories for c in h.pop("audit")] + [c for _, c in starts]
             + [c for _, batch in outputs for c in batch])
    audit = []
    for c in sorted(calls, key=lambda x: x["slot"]):
        fields = owners[c["slot"]]
        if any(k in c and c[k] != value for k, value in fields.items()):
            raise ValueError("Decision owner differs")
        audit.append(c | fields)
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Reused response or slot")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    pairs = sum(bool(c["pair"]) for c in checkpoints)
    if (len(episodes) != EVALUATIONS or len(audit) > CALL_CAP or scripted and physical
            or pairs != sum(c.get("arm") == "keep" for c in audit)):
        raise ValueError("Budget or assignment changed")
    return dict(study=STUDY, mode="scripted" if scripted else "model", blocks=BLOCKS, cohorts=COHORTS,
                plan_sha256=sha, design_sha256=plan["design_sha256"], learning_tasks=2*COHORTS,
                memory_writes=COHORTS, evaluation_tasks=EVALUATIONS, decision_ceiling=CALL_CAP,
                decision_calls=len(audit), physical_model_requests=physical,
                inspection_blocks=sum(s["gate"] == "eligible" for s in selected.values()),
                eligible_pairs=pairs, histories=histories, episodes=episodes, usage=usage_summary(audit),
                usage_by_phase={p: usage_summary([c for c in audit if c["phase"] == p])
                                for p in ("learning", "memory", "evaluation")}), audit
