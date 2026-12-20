"""One blind action per history, followed by independent decisions at matched states."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .competitive_design import instance
from .competitive_episode import learn
from .cross_model import invoke, save_same
from .persistence_recovery import _without_note
from .persistence_trial import partial
from .post_catalog import eligibility
from .repair import decide
from .withdrawal_design import (
    BLOCKS, CALL_CAP, EVALUATIONS, EXPOSURES, REPAIRS, SOURCE, SOURCE_CAP, STUDY,
    open_design, request, schedule, slot,
)


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["schedule"] != schedule() or plan["total_decision_cap"] != CALL_CAP:
        raise ValueError("Unregistered policy trial")
    owners = {f"formal-{i:04d}": dict(model=SOURCE, phase="learning" if i % 7 else "memory",
                                     cohort=(i-1)//7+1) for i in range(1, SOURCE_CAP+1)}
    for job in plan["schedule"]:
        fields = dict(model=SOURCE, phase="evaluation", block=job["block"])
        blind = fields | dict(turn=1, arm="prefix")
        if owners.setdefault(slot(job, 1, "prefix"), blind) != blind:
            raise ValueError("Incorrect prefix owner")
        for turn, arms in ((2, EXPOSURES), (3, ("bare", *REPAIRS))):
            for arm in arms:
                owners[slot(job, turn, arm)] = fields | dict(turn=turn, arm=arm, folder=job["folder"])
    if set(owners) != {f"formal-{i:04d}" for i in range(1, CALL_CAP+1)}:
        raise ValueError("Missing or reused slot")
    return owners


def matched(offers, note):
    """Check the entire native wire representation before either request is issued."""
    if not offers:
        return None
    normalized = {_without_note(req, note if arm in ("keep", "note") else None)
                  for arm, req in offers.items()}
    if len(normalized) != 1:
        raise ValueError("Current inputs differ across memory assignments")
    return digest(normalized.pop())


class Trial:
    def __init__(self, job, task):
        self.job = job
        self.task = task
        self.calls = []
        self.seconds = {}
        self.offers = {}
        self.last = {}
        self.phase = "blind"

    def expose(self, blind, reply, memory):
        req = request(self.task, self.job, 1, "prefix")
        if self.phase != "blind" or req.slot != blind.slot or req.wire_bytes() != blind.wire_bytes():
            raise ValueError("Blind decision crossed a history or public input boundary")
        self.phase = "exposed"
        # Reapply the one cached answer locally. Each world supplies its own receipts.
        state, stop = decide(self.task, req, "prefix", lambda _: reply, [])
        self.prefix = partial(self.task, state, stop)
        reason = eligibility(self.task, stop)
        if reason == "eligible":
            reason = "offered" if memory else "no_note"
        self.note = memory if reason == "offered" else None
        if not stop:
            for arm in self.job["exposure_order"] if self.note else ("bare",):
                self.offers[arm] = request(self.task, self.job, 2, arm,
                                           note=self.note if arm == "note" else None,
                                           feedback=state.get("tool_feedback"))
        self.inspection = dict(folder=self.job["folder"], reason=reason,
                               prefix_sha256=digest(canonical(self.prefix)), order=list(self.offers),
                               payloads={k: v.payload_sha256 for k, v in self.offers.items()},
                               shared_sha256=matched(self.offers, self.note))
        return self.inspection

    def compare(self, adapter):
        if self.phase != "exposed":
            raise ValueError("Unexpected second decision")
        self.phase = "compared"
        for arm, req in self.offers.items():
            if req.payload_sha256 != self.inspection["payloads"][arm]:
                raise ValueError("Changed second decision")
            task = deepcopy(self.task)
            state, stop = decide(task, req, arm, adapter, self.calls)
            edge = partial(task, state, stop, self.prefix["result"])
            self.seconds[arm] = task, edge
            if not stop:
                for name in REPAIRS if arm == "note" else ("bare",):
                    self.last[name] = request(task, self.job, 3, name,
                                              note=self.note if name == "keep" else None,
                                              feedback=state.get("tool_feedback"))
        pair = {k: v for k, v in self.last.items() if k in REPAIRS}
        if "bare" in self.last:
            _without_note(self.last["bare"], None)
        order = [arm for arm in self.job["final_order"] if arm in self.last]
        self.checkpoint = dict(folder=self.job["folder"], order=order,
                               parents={k: digest(canonical(row)) for k, (_, row) in self.seconds.items()},
                               shared_sha256=matched(pair, self.note),
                               payloads={k: v.payload_sha256 for k, v in self.last.items()})
        return self.checkpoint

    def finish(self, adapter):
        if self.phase != "compared":
            raise ValueError("Unexpected final decision")
        self.phase = "finished"
        branches = {k: dict(second=row, finals={}) for k, (_, row) in self.seconds.items()}
        for name in self.checkpoint["order"]:
            arm = "bare" if name == "bare" else "note"
            parent, row = self.seconds[arm]
            req = self.last[name]
            if (req.payload_sha256 != self.checkpoint["payloads"][name]
                    or digest(canonical(row)) != self.checkpoint["parents"][arm]):
                raise ValueError("Changed final decision")
            task = deepcopy(parent)
            state, stop = decide(task, req, name, adapter, self.calls)
            branches[arm]["finals"][name] = partial(task, state, stop or "decision_budget", row["result"])
        for task, row in self.seconds.values():
            if partial(task, row["state"], row["stop"], self.prefix["result"]) != row:
                raise ValueError("Parent mutation")
        if digest(canonical(self.prefix)) != self.inspection["prefix_sha256"]:
            raise ValueError("Prefix mutated")
        return self.job | dict(prefix=self.prefix, inspection=self.inspection,
                               recovery=self.checkpoint, branches=branches)


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    owners = allowed_slots(plan)
    sha = digest((root/"cross-plan.json").read_bytes())
    save_same(root/"cross-started.json", dict(plan_sha256=sha, scripted=scripted))
    held = {c["folder"]: c for c in design["evaluation"]}
    trials = [Trial(j, instance(root, held[j["folder"]])) for j in plan["schedule"]]

    def acquire(b):
        old = [c for c in design["learning"] if c["block"] == b]
        history = learn(b, [instance(root, c) for c in old], adapter)
        history.update(block=b, learned=old[0]["learned"])
        save_same(root/f"private-history-{b}.json", history)
        return history

    def blind(b):
        sample = next(t for t in trials if t.job["block"] == b)
        req = request(sample.task, sample.job, 1, "prefix")
        calls = []
        _, reply, _ = invoke(adapter, req, calls)
        save_same(root/f"blind-{b}.json", calls[0])
        return req, reply, calls[0]

    def compare(t):
        checkpoint = t.compare(adapter)
        save_same(root/f"gate-{t.job['start']:04d}.json", checkpoint)
        return checkpoint

    def finish(t):
        episode = t.finish(adapter)
        save_same(root/f"episode-{t.job['start']:04d}.json", episode)
        return episode

    blocks = range(1, BLOCKS+1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(acquire, blocks))
        bank = {h["block"]: h["memory"] for h in histories}
        prefixes = dict(zip(blocks, pool.map(blind, blocks), strict=True))
        offers = [t.expose(*prefixes[t.job["block"]][:2], bank[t.job["block"]]) for t in trials]
        save_same(root/"inspection-gates.json", offers)
        checkpoints = list(pool.map(compare, trials))
        save_same(root/"recovery-gates.json", checkpoints)
        episodes = list(pool.map(finish, trials))

    calls = ([c for h in histories for c in h.pop("audit")] + [prefixes[b][2] for b in blocks]
             + [c for t in trials for c in t.calls])
    audit = []
    for c in sorted(calls, key=lambda a: a["slot"]):
        fields = owners[c["slot"]]
        if any(k in c and c[k] != v for k, v in fields.items()):
            raise ValueError("Decision ownership mismatch")
        audit.append(c | fields)
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Reused response or slot")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    pairs = sum(g["shared_sha256"] is not None for g in checkpoints)
    if (len(episodes) != EVALUATIONS or len(audit) > CALL_CAP or scripted and physical
            or any(sum(c.get("arm") == arm for c in audit) != pairs for arm in REPAIRS)):
        raise ValueError("Budget or assignment changed")
    return dict(study=STUDY, mode="scripted" if scripted else "model", blocks=BLOCKS, cohorts=BLOCKS,
                plan_sha256=sha, design_sha256=plan["design_sha256"], learning_tasks=2*BLOCKS,
                memory_writes=BLOCKS, evaluation_tasks=EVALUATIONS, decision_ceiling=CALL_CAP,
                decision_calls=len(audit), physical_model_requests=physical, eligible_pairs=pairs,
                inspection_blocks=len({e["block"] for e in episodes
                                       if e["inspection"]["reason"] in ("offered", "no_note")}),
                histories=histories, episodes=episodes, usage=usage_summary(audit),
                usage_by_phase={p: usage_summary([c for c in audit if c["phase"] == p])
                                for p in ("learning", "memory", "evaluation")}), audit
