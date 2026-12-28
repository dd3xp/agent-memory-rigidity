"""One frozen batch, two model lanes. Private request logs support exact offline reconstruction."""

from concurrent.futures import ThreadPoolExecutor
import json

from research.build_reuse import canonical, digest
from . import awm64_fee as fee
from . import openness47_design as h
from .awm64_design import ARMS, LIMITS, MODELS, allowed_slots
from .awm64_memory import StudyRequest, induce, rule_library, successful, valid_library
from .cross_model import save_same
from .openness47_score import verify
from .openness47_trial import pair_digest
from .price44_request import ORDERS, remember, submit, valid_note
from .price44_trial import decide
from .schedule_offers import require
from .timing61_trial import ask


def bounded_sender(send, lane):
    remaining = LIMITS[lane]

    def guarded(url, body, key, kind):
        nonlocal remaining
        cfg = json.loads(body)["generationConfig"]
        require(kind == "google" and url.endswith("/models/" + MODELS[lane] + ":generateContent"))
        require(remaining > 0 and len(body) <= 32768 and cfg["maxOutputTokens"] == 8192
                and cfg["thinkingConfig"]["thinkingLevel"] == "HIGH")
        remaining -= 1
        return send(url, body, key, kind)
    return guarded


def learn(group, model, adapter, audit):
    episodes, actions = [], []
    for i, slot in enumerate(group["practice"]):
        spec = h.task(group, old=i)
        content = submit(slot, spec, previous=episodes[-1] if episodes else None).content
        action = decide(adapter, StudyRequest(slot, model, content), audit)
        verify(action, spec)
        require(action["delivered"] == (action["plan"] == h.display(h.A, group["names"])))
        plan = action["plan"]
        choices = None if plan is None else dict(zip("ABCDEFG", (ORDERS[int(b)] for b in plan), strict=True))
        episodes.append(dict(job=spec, choices=choices, submitted=plan is not None,
                             accepted=action["delivered"], charges=action["charges"], cost=action["cost"]))
        actions.append(action)
    traces = successful(episodes)
    notes = dict(facts=None, procedure=None, awm_lm=None, awm_rule=rule_library(traces, group["pick"]))
    for arm, slot in sorted(group["writing"].items(), key=lambda pair: pair[1]):
        packet = remember(slot, episodes).content
        if arm == "procedure":
            args = ask(adapter, StudyRequest(slot, model, packet), audit)
            if valid_note(args):
                notes[arm] = args["workflow"]
        elif traces:
            args = ask(adapter, induce(slot, model, packet["task_rules"], traces), audit)
            if valid_library(args):
                notes[arm] = args
    return dict(owner=group["owner"], old=actions, notes=notes)


def heldout(g, history, r, model):
    facts = [dict(job=h.task(g, old=i), accepted=x["delivered"], cost=x["cost"], totals=x["totals"])
             for i, x in enumerate(history["old"])]
    content = submit(r["slot"], h.task(g, item=r)).content
    content["historical_facts"] = facts
    note = history["notes"][r["arm"]]
    if note is not None:
        content["saved_experience"] = note
    req = StudyRequest(r["slot"], model, content)
    return req, pair_digest(req, facts, note)


def freeze(groups, histories, model):
    hashes, seen = {}, {}
    for g, hist in zip(groups, histories, strict=True):
        require(g["owner"] == hist["owner"])
        for start in range(0, 32, 4):
            block = g["sequence"][start:start+4]
            require(sorted(r["arm"] for r in block) == sorted(ARMS))
            for r in block:
                req, bare = heldout(g, hist, r, model)
                key = (g["owner"], r["width"], r["changed"])
                require(seen.setdefault(key, bare) == bare and len(req.wire_bytes()) <= 32768)
                hashes[req.slot] = req.sha256
    require(len(hashes) == 1024 and len(set(seen.values())) == len(seen) == 256)
    return hashes


def lane_run(folder, lane, groups, adapter, replay=False, interleave=None):
    def checkpoint(name, value):
        path = folder / lane / (name + ".json")
        if replay:
            require(path.read_bytes() == canonical(value) + b"\n")
        else:
            save_same(path, value)

    histories, audit, rows = [], [], []
    model = MODELS[lane]
    for group in groups:
        history = (fee.learn(group, adapter, audit) if lane == "fee" else
                   learn(group, model, adapter, audit))
        checkpoint(f"history-{group['owner']:02}", history)
        histories.append(history)
        if interleave and len(histories) == 1:
            interleave()

    hashes = (fee.freeze(groups, histories) if lane == "fee" else freeze(groups, histories, model))
    checkpoint("freeze", dict(requests=hashes, histories=digest(canonical(histories))))
    # Round-robin across writers. A matched block stays adjacent in execution.
    width = 2 if lane == "fee" else 4
    for start in range(0, len(groups[0]["sequence"]), width):
        for g, hist in zip(groups, histories, strict=True):
            for r in g["sequence"][start:start+width]:
                if lane == "fee":
                    result = fee.evaluate(g, hist, r, adapter, audit, hashes)
                    slot = r["visits"][0]
                else:
                    req, _ = heldout(g, hist, r, model)
                    require(hashes[req.slot] == req.sha256)
                    result = decide(adapter, req, audit)
                    verify(result, req.content["job"])
                    slot = req.slot
                row = dict(owner=g["owner"], slot=slot, result=result)
                checkpoint(slot, row)
                rows.append(row)
    require(len(rows) == (80 if lane == "fee" else 1024))
    out = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", out)
    return out


def execute(folder, plan, adapters, replay=False):
    slots = allowed_slots(plan)
    reports = {}

    def run(lane):
        callback = (lambda: run("fee")) if lane == "main35" else None
        reports[lane] = lane_run(folder, lane, plan[lane], adapters[lane], replay, callback)

    if replay:
        run("main31")
        run("main35")
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(run, ["main31", "main35"]))
    called = set()
    for lane, data in reports.items():
        require(sum(len(c["physical_attempts"]) for c in data["audit"]) <= LIMITS[lane])
        for c in data["audit"]:
            require(slots[c["slot"]]["lane"] == lane and c["slot"] not in called)
            called.add(c["slot"])
    require(len(reports) == 3)
    return reports
