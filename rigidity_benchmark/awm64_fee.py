"""Common-fee manipulation. Reprice a displayed service without changing the routes."""

from research.build_reuse import canonical
from . import reversal63_request as api
from .practice_fees import ADVANCE, LABELS, Tariff
from .schedule_offers import require
from .timing61_trial import ask


def material(g, r, service):
    job = api.material(g, r, service)
    price = dict(zip(LABELS, r["fees"], strict=True))
    for entry in job["services_per_ticket"]:
        entry["price"] = price[entry["service"]]
    return job


def experience(g, outcomes):
    history = api.experience(g, outcomes)
    for job, prior in zip(history, g["practice"]):
        job["original"] = material(g, prior, None)
    return history


def trace(r, service=None, routes=None):
    t = Tariff(r["rate"], *r["fees"])
    require(service in LABELS or service is None)
    paid = 2 * (ADVANCE + (getattr(t, service) if service else 0))
    bill = None
    if routes is not None:
        bill = paid = t.invoice(service, routes)
    return dict(service=service, routes=routes, delivered=bill is not None, paid=paid, bill=bill)


def request(g, r, service, history, note):
    return api.decide(r["visits"][int(service is not None)], material(g, r, service), history, note)


def play(g, r, history, note, adapter, audit, hashes=None):
    def decision(service):
        req = request(g, r, service, history, note)
        if hashes is not None:
            require(hashes[req.slot][str(service)] == req.sha256)
        return ask(adapter, req, audit)

    first = decision(None)
    if first is None:
        return trace(r)
    service = first["action"]
    second = decision(service)
    return trace(r, service, None if second is None else api.routes(g, service, second))


def learn(g, adapter, audit):
    old = []
    for r in g["practice"]:
        old.append(play(g, r, experience(g, old), None, adapter, audit))
    data = ask(adapter, api.remember(g["write"], experience(g, old)), audit)
    return dict(owner=g["owner"], practice=old, note=data["workflow"] if api.valid_note(data) else None)


def inputs(g, h, r):
    return experience(g, h["practice"]), h["note"] if r["arm"] == "procedure" else None


def freeze(groups, histories):
    bare, hashes = {}, {}
    for g, h in zip(groups, histories, strict=True):
        require(g["owner"] == h["owner"])
        for r in g["sequence"]:
            history, note = inputs(g, h, r)
            for service in (None, *LABELS):
                req = request(g, r, service, history, note)
                key = (g["owner"], r["menu"], service)
                sig = api.bare(req, material(g, r, service), history, note)
                require(len(req.wire_bytes()) <= 32768 and bare.setdefault(key, sig) == sig)
                hashes.setdefault(req.slot, {})[str(service)] = req.sha256
    require(len(bare) == 120 and len(hashes) == 160 and sum(map(len, hashes.values())) == 240)
    return hashes


def evaluate(g, h, r, adapter, audit, hashes):
    row = play(g, r, *inputs(g, h, r), adapter, audit, hashes)
    require(canonical(row) == canonical(trace(r, row["service"], row["routes"])))
    return row
