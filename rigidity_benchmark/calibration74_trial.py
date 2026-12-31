"""Development runs with fresh learning and frozen, stateless evaluation requests."""
from copy import deepcopy
from functools import partial
import json

from research.build_reuse import canonical, digest
from . import calibration74_design as d
from . import structure72_trial as original
from .cross_model import invoke, save_same
from .durable_native import DurableNative, InfrastructurePause, NativeArchive, send
from .schedule_offers import require
from .structure72_request import Request, execute
from .structure72_split import census


def decode(domain, job):
    if "tariff" not in job:
        return job
    result = deepcopy(job)
    table = result.pop("tariff")
    require(sorted(table.values()) == list(range(1, 10)))
    for row in result[d.FIELDS[domain]]:
        row[2] = table[row[2]]
    return result


def packet(group, history, case, model):
    req, _ = original.heldout(group, history, case, model)
    if case["display"] == "direct":
        return req
    require(case["display"] == "tariff")
    domain = group["domain"]
    body = deepcopy(req.content)
    codes = group["family"]["codes"]
    job = body["job"]
    for entry in job[d.FIELDS[domain]]:
        entry[2] = codes[entry[2]-1]
    job["tariff"] = dict(zip(codes, range(1, 10), strict=True))
    body["rules"]["acceptance"] += (
        " In the current job, the third entry is a tariff code. Look up its charge in tariff."
        " Fees in previous receipts are already numeric.")
    require(decode(domain, job) == req.content["job"])
    return Request(req.slot, model, body)


def freeze(plan, histories, *, make_request=packet, get_job=d.base.job):
    frozen = {}
    for group, h in zip(plan["groups"], histories, strict=True):
        require(group["owner"] == h["owner"])
        paired = {}
        for case in group["sequence"]:
            req = make_request(group, h, case, plan["model"])
            raw = req.wire_bytes()
            require(len(raw) <= 32768 and req.slot not in frozen)
            body = json.loads(raw)
            part = body["contents"][0]["parts"][0]
            payload = json.loads(part["text"])
            require(payload == req.content)
            require(payload.pop("saved_experience", None) == h["notes"][case["arm"]])
            require(set(payload) == {"operation", "rules", "job", "historical_facts"})
            require(decode(group["domain"], payload["job"]) == get_job(group, item=case))
            part["text"] = canonical(payload).decode()
            key = (case["width"], case["display"], case["changed"])
            value = digest(canonical(body))
            require(paired.setdefault(key, value) == value)
            frozen[req.slot] = req.sha256
        require(len(set(paired.values())) == len(d.CONDITIONS)//2)
    require(len(frozen) == d.N*len(d.CONDITIONS))
    return dict(histories=digest(canonical(histories)), requests=frozen)


class Transport(DurableNative):
    def __init__(self, root, plan, routes, keys, **kw):
        require(set(routes) == set(keys) == {"google"})
        kw.setdefault("sender", partial(send, timeout=900))
        super().__init__(root, d.slots(plan), routes, keys, **kw)
        self.spent = sum(1 for _ in (root / "attempts").glob("*.started"))

    def retry_after(self, provider, headers, ordinal):
        if provider.get("error") != "http":
            return None
        return super().retry_after(provider, headers, ordinal)

    def _wait(self, kind, earliest, first):
        if self.spent >= d.PHYSICAL:
            raise InfrastructurePause("Registered attempt budget reached")
        super()._wait(kind, earliest, first)
        self.spent += 1

    def __call__(self, req):
        require(type(req) is Request and req.kind == "google" and len(req.wire_bytes()) <= 32768)
        return super().__call__(req)


def run(folder, plan, adapter, replay=False, *, learn=original.learn, make_request=packet, get_job=d.base.job):
    def checkpoint(name, value):
        path = folder / "suite" / (name + ".json")
        if replay:
            require(path.read_bytes() == canonical(value) + b"\n")
        else:
            save_same(path, value)

    histories, audit, rows = [], [], []
    model = plan["model"]
    checkpoint("allocation", plan)
    for g in plan["groups"]:
        history = learn(g, model, adapter, audit)
        checkpoint(f"history-{g['owner']:02}", history)
        histories.append(history)
    frozen = freeze(plan, histories, make_request=make_request, get_job=get_job)
    checkpoint("freeze", frozen)
    for g, h in zip(plan["groups"], histories, strict=True):
        for spec in g["sequence"]:
            req = make_request(g, h, spec, model)
            require(frozen["requests"][req.slot] == req.sha256)
            _, reply, args = invoke(adapter, req, audit)
            job = decode(g["domain"], req.content["job"])
            result = execute(g["domain"], job, args, reply.status)
            require(result["delivered"] == (result["plan"] in d.base.anchors(g)))
            if result["delivered"]:
                require(result["cost"] == d.base.feasible(g["domain"], job)[result["plan"]])
            row = dict(owner=g["owner"], slot=req.slot, result=result)
            checkpoint(req.slot, row)
            rows.append(row)
    require(len(rows) == d.N*len(d.CONDITIONS))
    require(len(audit) == d.LOGICAL and {x["slot"] for x in audit} == set(d.slots(plan)))
    require(sum(len(x["physical_attempts"]) for x in audit) <= d.PHYSICAL)
    out = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", out)
    return out


def verify_cell(folder, cell, *, design=d, runner=run):
    plan = design.build(cell)
    design.qualify(plan)
    archive = NativeArchive(folder / "rpc")
    out = runner(folder, plan, archive, replay=True)
    archive.complete()
    census(archive.root, archive.slots, archive.attempts)
    require({x.name for x in (archive.root / "results").iterdir()} == {s + ".json" for s in archive.slots})
    return out
