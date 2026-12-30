"""Practice, freeze four arms, then run matched blocks. Replay needs no network or keys."""
import json

from research.build_reuse import canonical, digest
from . import structure72_design as d
from .awm64_memory import induce, rule_library, successful, valid_library
from .cross_model import invoke, save_same
from .durable_native import DurableNative, InfrastructurePause, NativeArchive
from .openness47_score import verify
from .price44_request import ORDERS, remember, valid_note
from .price44_trial import decide
from .schedule_offers import require
from .structure72_request import Request, TASK, TOOLS, PRICE, execute, request_content
from .timing61_trial import ask


class LimitedNative(DurableNative):
    """One serial client per cell. Count previous intents even after a restart."""
    def __init__(self, root, plan, routes, keys, **kwargs):
        super().__init__(root, d.slots(plan), routes, keys, **kwargs)
        self.spent = sum(1 for _ in (root / "attempts").glob("*.started"))

    def _wait(self, kind, earliest, first):
        if self.spent >= d.CAP:
            raise InfrastructurePause("Physical attempt cap reached")
        super()._wait(kind, earliest, first)
        self.spent += 1

    def __call__(self, req):
        require(type(req) is Request and len(req.wire_bytes()) <= 32768)
        return super().__call__(req)


def action(domain, request, adapter, audit):
    spec = request.content["job"]
    if domain == "rollup":
        result = decide(adapter, request, audit)
        verify(result, spec)
    else:
        _, response, args = invoke(adapter, request, audit)
        result = execute(domain, spec, args, response.status)
    possible = d.feasible(domain, spec)
    require(result["delivered"] == (result["plan"] in possible))
    if result["delivered"]:
        require(result["cost"] == possible[result["plan"]])
    return result


def materials(domain, episodes, pick):
    if domain == "rollup":
        traces = successful(episodes)
        return remember("", episodes).content, traces, rule_library(traces, pick)
    packet = dict(operation="save_workflow_memory", completed_jobs=episodes,
                  task_rules=dict(job=TASK[domain]["job"], acceptance=TASK[domain]["acceptance"], price=PRICE),
                  assignment="Call save_workflow once. Write a usable procedure from your own two jobs "
                             "for future jobs with these IDs. Maximum 160 words and 2048 UTF-8 bytes.")
    traces = [dict(task=domain, observation=e["job"],
                   actions=[dict(name=TOOLS[domain], args=e["choices"])],
                   outcome=dict(accepted=True, cost=e["cost"])) for e in episodes if e["accepted"]]
    library = dict(workflows=[traces[pick % len(traces)]]) if traces else None
    return packet, traces, library


def learn(group, model, adapter, audit):
    episodes, old = [], []
    domain = group["domain"]
    for i, slot in enumerate(group["practice"]):
        spec = d.job(group, old=i)
        content = request_content(domain, spec, episodes[-1] if episodes else None)
        outcome = action(domain, Request(slot, model, content), adapter, audit)
        plan = outcome["plan"]
        choices = None
        if plan is not None:
            choices = (dict(zip("ABCDEFG", (ORDERS[int(b)] for b in plan), strict=True))
                       if domain == "rollup" else dict(order=list(plan)))
        episodes.append(dict(job=spec, choices=choices, submitted=plan is not None,
                             accepted=outcome["delivered"], charges=outcome["charges"], cost=outcome["cost"]))
        old.append(outcome)
    packet, traces, rule = materials(domain, episodes, group["pick"])
    notes = dict(facts=None, procedure=None, awm_lm=None, awm_rule=rule)
    for arm, slot in sorted(group["writing"].items(), key=lambda pair: pair[1]):
        if arm == "procedure":
            args = ask(adapter, Request(slot, model, packet), audit)
            if valid_note(args):
                notes[arm] = args["workflow"]
        elif traces:
            record = induce(slot, model, packet["task_rules"], traces).content
            if domain != "rollup":
                record["assignment"] = record["assignment"].replace("future roll-ups", "future jobs")
            args = ask(adapter, Request(slot, model, record), audit)
            if valid_library(args):
                notes[arm] = args
    return dict(owner=group["owner"], old=old, notes=notes)


def heldout(g, history, r, model):
    facts = [dict(job=d.job(g, old=i), accepted=x["delivered"], cost=x["cost"], totals=x["totals"])
             for i, x in enumerate(history["old"])]
    content = request_content(g["domain"], d.job(g, item=r))
    content["historical_facts"] = facts
    note = history["notes"][r["arm"]]
    if note is not None:
        content["saved_experience"] = note
    req = Request(r["slot"], model, content)
    body = json.loads(req.wire_bytes())
    part = body["contents"][0]["parts"][0] if req.kind == "google" else body["input"][0]["content"][0]
    bare = json.loads(part["text"])
    require(bare.pop("saved_experience", None) == note)
    require(set(bare) == {"operation", "rules", "job", "historical_facts"} and bare["historical_facts"] == facts)
    part["text"] = canonical(bare).decode()
    return req, digest(canonical(body))


def freeze(groups, histories, model):
    hashes, seen = {}, {}
    for g, history in zip(groups, histories, strict=True):
        require(g["owner"] == history["owner"])
        for start in range(0, 32, 4):
            block = g["sequence"][start:start+4]
            require(sorted(r["arm"] for r in block) == sorted(d.ARMS))
            for r in block:
                req, bare = heldout(g, history, r, model)
                key = (g["owner"], r["width"], r["changed"])
                require(seen.setdefault(key, bare) == bare and len(req.wire_bytes()) <= 32768)
                hashes[req.slot] = req.sha256
    require(len(hashes) == 1024 and len(set(seen.values())) == len(seen) == 256)
    return dict(requests=hashes, histories=digest(canonical(histories)))


def run(folder, plan, adapter, replay=False):
    def checkpoint(name, value):
        path = folder / "suite" / (name + ".json")
        if replay:
            require(path.read_bytes() == canonical(value) + b"\n")
        else:
            save_same(path, value)

    model, groups = plan["model"], plan["groups"]
    histories, audit, rows = [], [], []
    checkpoint("allocation", plan)
    for group in groups:
        history = learn(group, model, adapter, audit)
        checkpoint(f"history-{group['owner']:02}", history)
        histories.append(history)
    frozen = freeze(groups, histories, model)
    checkpoint("freeze", frozen)
    for start in range(0, 32, 4):
        for g, hist in zip(groups, histories, strict=True):
            for r in g["sequence"][start:start+4]:
                req, _ = heldout(g, hist, r, model)
                require(frozen["requests"][req.slot] == req.sha256)
                result = action(g["domain"], req, adapter, audit)
                row = dict(owner=g["owner"], slot=req.slot, result=result)
                checkpoint(req.slot, row)
                rows.append(row)
    require(len(rows) == 1024 and len(audit) == len({x["slot"] for x in audit}) <= 1152
            and sum(len(c["physical_attempts"]) for c in audit) <= d.CAP)
    out = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", out)
    return out


def verify_cell(folder, cell):
    plan = d.build(cell)
    d.qualify(plan)
    archive = NativeArchive(folder / "rpc")
    out = run(folder, plan, archive, replay=True)
    archive.complete()
    markers = {p.stem for p in (archive.root / "attempts").glob("*.started")}
    require(markers == {s[:-5] for s in archive.attempts})
    return out
