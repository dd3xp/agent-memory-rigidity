"""One independent learning history and 24 stateless decisions per crossed block."""
from functools import partial
import json

from research.build_reuse import canonical, digest
from . import replanning73_design as d
from . import structure72_design as tasks
from . import structure72_trial as original
from .cross_model import save_same
from .durable_native import DurableNative, InfrastructurePause, NativeArchive, send
from .price44_request import ORDERS
from .schedule_offers import require
from .structure72_request import Request
from .structure72_split import census


def choices(domain, plan):
    if domain == "rollup":
        return dict(zip("ABCDEFG", (ORDERS[int(x)] for x in plan), strict=True))
    require(domain == "route")
    return dict(order=list(plan))


def card(domain, actual_plan, arm):
    """Build the matched pair only from the first successful practice action."""
    require(arm in ("instruction", "record"))
    verb = "use" if arm == "instruction" else "I used"
    action = choices(domain, actual_plan)
    if domain == "rollup":
        lines = [f"For these streams, {verb} the following operation orders."]
        lines.extend(f"{k}: {v}" for k, v in action.items())
        lines.append("Meet the current target and volume range, then minimize the total charge.")
    else:
        lines = [f"For these hubs, {verb} the following route.",
                 "Intermediate hubs: " + " ".join(action["order"]),
                 "Use only current arcs, then minimize the total charge."]
    return "\n".join(lines)


def packet(g, h, r, model):
    plain, _ = original.heldout(g, h, dict(r, arm="facts"), model)
    content = plain.content
    domain, arm, aid = g["domain"], r["arm"], r["aid"]
    require(arm in d.ARMS and aid in d.AIDS and g["owner"] == h["owner"])
    old = next((x["plan"] for x in h["old"] if x["delivered"]), None)
    if arm == "procedure":
        memory = h["notes"]["procedure"]
    elif arm in ("instruction", "record") and old is not None:
        memory = card(domain, old, arm)
    else:
        memory = None
    if memory is not None:
        content["saved_experience"] = memory
    if aid != "none":
        fees = tasks.feasible(domain, content["job"])
        plans = tasks.anchors(g)[::(-1 if g["first"] else 1)]
        require(set(plans) == set(fees) and len(fees) == 2)
        listing = [dict(action=choices(domain, p)) for p in plans]
        if aid == "priced":
            for entry, p in zip(listing, plans, strict=True):
                entry["total_charge"] = fees[p]
        content["legal_plans"] = listing
    return Request(r["slot"], model, content)


def freeze(plan, histories):
    frozen = {}
    for g, h in zip(plan["groups"], histories, strict=True):
        bare, actions, notes, no_totals = {}, {}, {}, {}
        for r in g["sequence"]:
            req = packet(g, h, r, plan["model"])
            raw = req.wire_bytes()
            require(len(raw) <= 32768 and req.slot not in frozen)
            wire = json.loads(raw)
            part = (wire["contents"][0]["parts"][0] if req.kind == "google"
                    else wire["input"][0]["content"][0])
            value = json.loads(part["text"])
            require(value == req.content)
            note = value.pop("saved_experience", None)
            require(notes.setdefault(r["arm"], note) == note)
            listing = value.pop("legal_plans", None)
            require((listing is None) == (r["aid"] == "none"))
            if listing is not None:
                require(len(listing) == 2)
                require(actions.setdefault("order", [x["action"] for x in listing]) ==
                        [x["action"] for x in listing])
                totals = [x.pop("total_charge", None) for x in listing]
                if r["aid"] == "priced":
                    require(sorted(totals) == [22, 34])
                    require(totals[g["first"]] == (34 if r["changed"] else 22))
                else:
                    require(totals == [None, None])
                require(no_totals.setdefault("menu", listing) == listing)
            require(set(value) == {"operation", "rules", "job", "historical_facts"})
            part["text"] = canonical(value).decode()
            summary = digest(canonical(wire))
            require(bare.setdefault(r["changed"], summary) == summary)
            frozen[req.slot] = req.sha256
        require(len(set(bare.values())) == 2 and notes["facts"] is None)
        require(notes["procedure"] == h["notes"]["procedure"])
        if notes["instruction"] is not None:
            require(notes["record"] == notes["instruction"].replace(", use ", ", I used ", 1))
        else:
            require(notes["record"] is None and not any(x["delivered"] for x in h["old"]))
    require(len(frozen) == d.N * len(d.CONDITIONS))
    return dict(histories=digest(canonical(histories)), requests=frozen)


class Transport(DurableNative):
    def __init__(self, root, plan, routes, keys, **kw):
        kw.setdefault("sender", partial(send, timeout=900))
        super().__init__(root, d.slots(plan), routes, keys, **kw)
        self.spent = sum(1 for _ in (root / "attempts").glob("*.started"))

    def retry_after(self, provider, headers, ordinal):
        # A partial or unconfirmed transmission cannot establish non-delivery.
        if provider.get("error") != "http":
            return None
        return super().retry_after(provider, headers, ordinal)

    def _wait(self, kind, earliest, first):
        if self.spent >= d.PHYSICAL:
            raise InfrastructurePause("Registered attempt budget reached")
        super()._wait(kind, earliest, first)
        self.spent += 1

    def __call__(self, req):
        require(type(req) is Request and len(req.wire_bytes()) <= 32768)
        return super().__call__(req)


def run(folder, plan, adapter, replay=False):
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
        history = original.learn(g, model, adapter, audit)
        checkpoint(f"history-{g['owner']:02}", history)
        histories.append(history)
    frozen = freeze(plan, histories)
    checkpoint("freeze", frozen)
    for g, h in zip(plan["groups"], histories, strict=True):
        for spec in g["sequence"]:
            req = packet(g, h, spec, model)
            require(frozen["requests"][req.slot] == req.sha256)
            result = original.action(g["domain"], req, adapter, audit)
            row = dict(owner=g["owner"], slot=req.slot, result=result)
            checkpoint(req.slot, row)
            rows.append(row)
    require(len(rows) == d.N * len(d.CONDITIONS))
    require(len(audit) == d.LOGICAL and {x["slot"] for x in audit} == set(d.slots(plan)))
    require(sum(len(x["physical_attempts"]) for x in audit) <= d.PHYSICAL)
    out = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", out)
    return out


def verify_cell(folder, cell):
    plan = d.build(cell)
    d.qualify(plan)
    archive = NativeArchive(folder / "rpc")
    out = run(folder, plan, archive, replay=True)
    archive.complete()
    census(archive.root, archive.slots, archive.attempts)
    require({x.name for x in (archive.root / "results").iterdir()} == {s + ".json" for s in archive.slots})
    return out
