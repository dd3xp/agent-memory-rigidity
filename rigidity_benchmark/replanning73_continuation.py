"""Resume only never-issued, independently frozen tests of the interrupted v73 panel."""
import json

from research.build_reuse import canonical, digest
from . import replanning73_design as design
from . import replanning73_interruption as gap
from . import replanning73_trial as trial
from .native_codec import blank_usage
from .schedule_offers import require
from .structure72_split import census, file_digest

PRIOR_INTENTS = 891
REMAINING = 838


def select(plan, frozen, sent, terminal):
    require(plan["cell"] == gap.CELL)
    order = [r["slot"] for g in plan["groups"] for r in g["sequence"]]
    require(len(order) == len(set(order)) == len(frozen) and set(order) == set(frozen))
    require(order[gap.OBSERVED] == gap.GAP and sent - terminal == {gap.GAP} and terminal < sent)
    remaining = order[gap.OBSERVED + 1:]
    require(len(remaining) == REMAINING and remaining[0] == "formal-0350")
    require(set(design.slots(plan)) - set(remaining) == sent)
    require({frozen[k] for k in remaining}.isdisjoint(frozen[k] for k in sent & set(order)))
    return remaining


def prepare(source, roster, receipt):
    """Authenticate the stopped tree and reconstruct input bytes without scoring any tests."""
    require(file_digest(source) == roster)
    suite, rpc = source / "suite", source / "rpc"
    plan = design.build(gap.CELL)
    design.qualify(plan)
    require((suite / "allocation.json").read_bytes() == canonical(plan) + b"\n")
    histories = [json.loads((suite / f"history-{g['owner']:02}.json").read_bytes()) for g in plan["groups"]]
    frozen = trial.freeze(plan, histories)
    require((suite / "freeze.json").read_bytes() == canonical(frozen) + b"\n")
    sent = {p.stem for p in (rpc / "requests").glob("*.body")}
    terminal = {p.stem for p in (rpc / "results").glob("*.json")}
    intents = list((rpc / "attempts").glob("*.started"))
    require(len(intents) == PRIOR_INTENTS and {p.name.split(".")[0] for p in intents} == sent)
    require({p.stem for p in (rpc / "requests").glob("*.json")} == sent)
    require({p.stem for p in suite.glob("formal-*.json")} == terminal & frozen["requests"].keys())
    remaining = select(plan, frozen["requests"], sent, terminal)
    inputs = {}
    for group, history in zip(plan["groups"], histories, strict=True):
        for spec in group["sequence"]:
            slot = spec["slot"]
            if slot in terminal:
                continue
            req = trial.packet(group, history, spec, plan["model"])
            require(req.sha256 == frozen["requests"][slot])
            if slot == gap.GAP:
                gap._last_attempt(rpc, req, receipt)
            else:
                inputs[slot] = req
    require(list(inputs) == remaining)
    return plan, inputs


class SuffixTransport(trial.Transport):
    """Charge the original attempts and restrict new sends by both slot and wire bytes."""
    def __init__(self, root, plan, inputs, routes, keys, **kw):
        require(plan["cell"] == gap.CELL and not root.exists())
        super().__init__(root, plan, routes, keys, **kw)
        order = [r["slot"] for g in plan["groups"] for r in g["sequence"]]
        require(list(inputs) == order[gap.OBSERVED + 1:] and len(inputs) == REMAINING)
        self.allowed = {s: self.allowed[s] for s in inputs}
        self.queue = iter((s, req.sha256, req.payload_sha256) for s, req in inputs.items())
        self.expected = next(self.queue)
        self.spent = PRIOR_INTENTS

    def __call__(self, req):
        require((req.slot, req.sha256, req.payload_sha256) == self.expected)
        self.expected = next(self.queue, None)
        return super().__call__(req)


def missing(rpc, req, spec):
    """Recognize only a first attempt cut off immediately after the two start events."""
    stem = req.slot + ".attempt-1"
    path = rpc / "attempts" / (stem + ".json")
    require({p.name for p in path.parent.glob(req.slot + ".*")} ==
            {stem + ext for ext in (".started", ".json", ".response")})
    require(not (rpc / "results" / (req.slot + ".json")).exists())
    require((rpc / "requests" / (req.slot + ".body")).read_bytes() == req.wire_bytes())
    require(json.loads(req.wire_bytes())["store"] is False and req.kind == "responses")
    start = gap._read(path.with_suffix(".started"))
    row = gap._read(path)
    header = gap._read(rpc / "requests" / (req.slot + ".json"))
    require(header == dict(**spec, slot=req.slot, kind=req.kind, path=req.path, effort_requested="high",
                           content_sha256=req.content_sha256, request_sha256=req.sha256,
                           payload_sha256=req.payload_sha256))
    require(all(start[k] == row[k] == header[k] for k in ("model", "slot", "request_sha256", "payload_sha256")))
    require(start["ordinal"] == row["ordinal"] == 1 and row["kind"] == req.kind)
    require(row["http_status"] == 200 and row["retry_at_unix"] is None and row["network_error"] is None)
    raw = path.with_suffix(".response").read_bytes()
    require(row["raw_response"] == stem + ".response" and digest(raw) == row["raw_sha256"])
    require(req.decode_response(req.kind, raw) == row["provider"] ==
            dict(error="incomplete_responses_stream", usage=blank_usage()))
    gap.incomplete(raw, req.model)
    return dict(slot=req.slot, receipt=digest(path.read_bytes()), status="unknown", usage=None)


def run(folder, plan, inputs, adapter, replay=False):
    """There is never an action, cost, or imputed model reply for a missing decision."""
    slots = design.slots(plan)
    rows, audit, gaps = {}, [], []
    consecutive = 0
    for slot, req in inputs.items():
        require(slot == req.slot and slots[slot]["phase"] == "test")
        path = folder / "suite" / (slot + ".json")
        if replay and not (adapter.root / "results" / path.name).exists():
            record = missing(adapter.root, req, slots[slot])
        else:
            try:
                action = trial.original.action("route", req, adapter, audit)
            except trial.InfrastructurePause:
                if replay:
                    raise
                record = missing(adapter.root, req, slots[slot])
            else:
                rows[slot] = action
                record = dict(slot=slot, owner=slots[slot]["owner"], result=action)
        if replay:
            require(path.read_bytes() == canonical(record) + b"\n")
        else:
            trial.save_same(path, record)
        if slot in rows:
            consecutive = 0
            continue
        gaps.append(record)
        consecutive += 1
        if consecutive >= 2 or len(gaps) >= 3:
            raise trial.InfrastructurePause("Repeated truncated streams require service diagnosis")
    require(len(audit) == len(rows) and len(rows) + len(gaps) == REMAINING)
    physical = sum(len(r["physical_attempts"]) for r in audit) + len(gaps)
    require(physical + PRIOR_INTENTS <= design.PHYSICAL)
    return dict(rows=rows, audit=audit, gaps=gaps, physical=physical)


def verify(folder, plan, inputs):
    archive = trial.NativeArchive(folder / "rpc")
    out = run(folder, plan, inputs, archive, replay=True)
    absent = {row["slot"] for row in out["gaps"]}
    require(archive.slots == out["rows"].keys() and archive.slots | absent == inputs.keys())
    census(archive.root, set(inputs), archive.attempts | {s + ".attempt-1.json" for s in absent})
    require({p.name for p in (folder / "suite").iterdir()} == {s + ".json" for s in inputs})
    require({p.name for p in (archive.root / "results").iterdir()} == {s + ".json" for s in archive.slots})
    return out
