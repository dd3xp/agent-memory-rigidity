"""Offline audit and descriptive bounds for the v73 interrupted routing panel."""
from collections import Counter, defaultdict
import json

from research.build_reuse import canonical, digest
from . import replanning73_design as design
from . import replanning73_score as score
from . import replanning73_trial as trial
from .durable_native import NativeArchive
from .native_codec import attempt_projection, blank_usage
from .schedule_offers import require
from .stream_overload import _events, unique
from .structure72_split import census, file_digest

CELL = "l56-route"
GAP = "formal-0286"
OWNER = 30
OBSERVED = 697


def _read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def incomplete(raw, model):
    events = _events(raw)
    require([e["type"] for e in events] == ["response.created", "response.in_progress"])
    identifier = events[0]["response"]["id"]
    require(isinstance(identifier, str) and identifier)
    for event in events:
        data = event["response"]
        require(data["id"] == identifier and data["model"] == model)
        require(data["status"] == "in_progress" and data["store"] is False)
        require(data["output"] == [] and data.get("usage") is None and not data.get("error"))


def _last_attempt(rpc, req, pin):
    """Verify the unresolved physical attempt without constructing a model reply."""
    require(req.slot == GAP and req.kind == "responses" and req.model == design.CELLS[CELL][0])
    path = rpc / "attempts" / (GAP + ".attempt-1.json")
    require(digest(path.read_bytes()) == pin and not (rpc / "results" / (GAP + ".json")).exists())
    meta = _read(path)
    intent = _read(path.with_suffix(".started"))
    body = (rpc / "requests" / (GAP + ".body")).read_bytes()
    require(body == req.wire_bytes() and json.loads(body)["store"] is False)
    spec = _read(rpc / "requests" / (GAP + ".json"))
    require(spec == dict(cell=CELL, owner=OWNER, phase="test", slot=GAP, effort_requested="high",
                         model=req.model, kind=req.kind, path=req.path, content_sha256=req.content_sha256,
                         request_sha256=req.sha256, payload_sha256=req.payload_sha256))
    require(all(intent[k] == meta[k] == spec[k] for k in ("model", "slot", "request_sha256", "payload_sha256")))
    require(intent["ordinal"] == meta["ordinal"] == 1 and meta["http_status"] == 200)
    require(meta["network_error"] is None and meta["retry_at_unix"] is None and meta["kind"] == req.kind)
    raw = path.with_suffix(".response").read_bytes()
    require(meta["raw_response"] == path.with_suffix(".response").name and digest(raw) == meta["raw_sha256"])
    require(req.decode_response(req.kind, raw) == meta["provider"] ==
            dict(error="incomplete_responses_stream", usage=blank_usage()))
    incomplete(raw, req.model)
    return attempt_projection(meta["provider"], pin)


def _usage(plan, audit, gap):
    phases = design.slots(plan)
    groups = defaultdict(Counter)

    def add(phase, attempt):
        bucket = groups[phase]
        bucket["calls"] += 1
        bucket["status_" + attempt["status"]] += 1
        for key in ("input_tokens", "output_tokens", "reasoning_tokens"):
            value = attempt["usage"][key]
            if value is None:
                bucket[key + "_unknown"] += 1
            else:
                require(type(value) is int and value >= 0)
                bucket[key + "_reported"] += value

    for record in audit:
        phase = phases.pop(record["slot"])["phase"]
        *earlier, final = record["physical_attempts"]
        for prior in earlier:
            add("prior_attempts", prior)
        add(phase, final)
    add("unresolved", gap)
    require(len(phases) == 839 and sum(b["calls"] for b in groups.values()) == 891)
    return dict(groups)


def verify(folder, roster_sha, gap_sha):
    """Bind every stored file, replay observed slots and stop exactly at the missing response."""
    require(file_digest(folder) == roster_sha)
    plan = design.build(CELL)
    design.qualify(plan)
    suite, rpc = folder / "suite", folder / "rpc"
    archive = NativeArchive(rpc)
    names = set()

    def check(name, value):
        file = suite / (name + ".json")
        require(file.read_bytes() == canonical(value) + b"\n")
        names.add(file.name)

    check("allocation", plan)
    histories, audit = [], []
    for group in plan["groups"]:
        history = trial.original.learn(group, plan["model"], archive, audit)
        check(f"history-{group['owner']:02}", history)
        histories.append(history)
    frozen = trial.freeze(plan, histories)
    check("freeze", frozen)
    sequence = [(g, h, r) for g, h in zip(plan["groups"], histories, strict=True) for r in g["sequence"]]
    rows = {}
    for group, history, spec in sequence[:OBSERVED]:
        req = trial.packet(group, history, spec, plan["model"])
        require(req.sha256 == frozen["requests"][req.slot])
        result = trial.original.action("route", req, archive, audit)
        check(req.slot, dict(owner=group["owner"], slot=req.slot, result=result))
        rows[req.slot] = result
    group, history, spec = sequence[OBSERVED]
    req = trial.packet(group, history, spec, plan["model"])
    require(group["owner"] == OWNER and req.slot == GAP and req.sha256 == frozen["requests"][GAP])
    gap = _last_attempt(rpc, req, gap_sha)
    require({p.name for p in suite.iterdir()} == names)
    require(len(rows) == OBSERVED and len(archive.slots) == len(audit) == 889 and len(archive.attempts) == 890)
    require({p.name for p in (rpc / "results").iterdir()} == {s + ".json" for s in archive.slots})
    census(rpc, archive.slots | {GAP}, archive.attempts | {GAP + ".attempt-1.json"})
    return dict(usage=_usage(plan, audit, gap), descriptive=describe(plan, rows))


def bounds(blocks, terms):
    """Bounds in signed counts. Retain any observed side of an incomplete pair."""
    known = lower = upper = complete = 0
    for block in blocks:
        complete += block.keys() >= terms.keys()
        for key, coefficient in terms.items():
            if key in block:
                known += coefficient * block[key]["old"]
            else:
                lower += min(0, coefficient)
                upper += max(0, coefficient)
    return dict(assigned=len(blocks), complete=complete, observed_terms_sum=known,
                min_total=known + lower, max_total=known + upper)


def describe(plan, rows):
    """No directional tests, fitted values or replacement observations."""
    blocks = []
    seen = set()
    for g in plan["groups"]:
        old, alt = design.tasks.anchors(g)
        block = {}
        for spec in g["sequence"]:
            slot = spec["slot"]
            if slot not in rows:
                continue
            seen.add(slot)
            action = rows[slot]
            delivered = action["delivered"]
            require(delivered == (action["plan"] in (old, alt)))
            same = action["plan"] == old
            if delivered:
                require(action["cost"] == (34 if same == spec["changed"] else 22))
            block[spec["changed"], spec["aid"], spec["arm"]] = dict(
                old=int(same), ok=delivered, cost=action["cost"], submitted=action["plan"] is not None)
        blocks.append(block)
    require(seen == rows.keys() and len(blocks) == design.N)
    assigned = {}
    for changed, tag in ((False, "stable"), (True, "reversed")):
        assigned[tag] = {}
        for aid in design.AIDS:
            valid = {arm: [b[changed, aid, arm] for b in blocks if (changed, aid, arm) in b]
                     for arm in design.ARMS}
            pairs = {}
            for name, (left, right) in score.COMPARISONS.items():
                a, b = (changed, aid, left), (changed, aid, right)
                joint = [row for row in blocks if a in row and b in row]
                pairs[name] = score.paired([r[a] for r in joint], [r[b] for r in joint])
            assigned[tag][aid] = dict(arms={k: score.measures(v) for k, v in valid.items()}, pairs=pairs)

    def contrast(aid, sign=1, kind="natural"):
        left, right = score.COMPARISONS[kind]
        return {(True, aid, right): sign, (True, aid, left): -sign}

    terms = dict(natural=contrast("none"), wording=contrast("none", kind="wording"),
                 show_plans=contrast("none") | contrast("feasible", -1),
                 show_prices=contrast("feasible") | contrast("priced", -1),
                 show_both=contrast("none") | contrast("priced", -1))
    return dict(observed=assigned, decisions=len(rows), planned=design.N * len(design.CONDITIONS),
                complete_histories=sum(len(b) == 24 for b in blocks),
                bounds={k: bounds(blocks, v) for k, v in terms.items()})
