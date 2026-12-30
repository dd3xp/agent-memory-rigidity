"""v72 Gemini 3.1 route block after a first-practice transport gap.

No network capability here. Historical slots are replayed read-only from
their receipts. The provider adapter can only be given unopened slots.
"""
import json

from research.build_reuse import canonical, digest
from . import structure72_design as d
from . import structure72_trial as trial
from .cross_model import save_same
from .durable_native import NativeArchive
from .schedule_offers import require
from .structure72_request import Request, request_content

CELL = "g31-route"
STOP = "formal-0433"
MISSING = 13
PRIOR_COUNT = 49


def partition(plan):
    require(plan["cell"] == CELL)
    d.qualify(plan)
    slots = d.slots(plan)
    before = {k for k, r in slots.items() if r["owner"] < MISSING and r["phase"] != "test"}
    reserved = {k for k, r in slots.items() if r["owner"] == MISSING}
    require(len(before) == 48 and len(reserved) == 36 and plan["groups"][12]["practice"][0] == STOP)
    permitted = {k: r for k, r in slots.items() if k not in before | reserved}
    require(len(permitted) == 1068 and sum(r["phase"] == "test" for r in permitted.values()) == 992)
    return before, reserved, permitted


def file_digest(root):
    roster = {p.relative_to(root).as_posix(): digest(p.read_bytes()) for p in root.rglob("*") if p.is_file()}
    return digest(json.dumps(roster, sort_keys=True, separators=(",", ":")).encode())


def get(p):
    return json.loads(p.read_bytes())


def census(root, slots, attempts):
    require({p.name for p in (root / "requests").iterdir()} ==
            {slot + ext for slot in slots for ext in (".body", ".json")})
    require({p.name for p in (root / "attempts").iterdir()} ==
            {a[:-5] + ext for a in attempts for ext in (".json", ".started", ".response")})
    for name in attempts:
        file = root / "attempts" / name
        start, final = get(file.with_suffix(".started")), get(file)
        require(all(start[k] == final[k] for k in ("slot", "ordinal", "model", "payload_sha256", "request_sha256")))
        require(final["raw_response"] == file.with_suffix(".response").name)
        require(digest(file.with_suffix(".response").read_bytes()) == final["raw_sha256"])


def authenticate(before, pin):
    """Account for the unanswered attempt separately. Never turn it into an action."""
    plan = d.build(CELL)
    known, reserved, permitted = partition(plan)
    require(file_digest(before) == pin and get(before / "suite/allocation.json") == plan)
    rpc = before / "rpc"
    require({p.name for p in (rpc / "results").iterdir()} == {k + ".json" for k in known})
    raw = NativeArchive(rpc)
    histories, audit = [], []
    for g in plan["groups"][:12]:
        h = trial.learn(g, plan["model"], raw, audit)
        require(get(before / "suite" / f"history-{g['owner']:02}.json") == h)
        histories.append(h)
    require(raw.slots == known and len(raw.attempts) == 48)
    unknown = STOP + ".attempt-1.json"
    census(rpc, known | {STOP}, raw.attempts | {unknown})
    g = plan["groups"][MISSING - 1]
    req = Request(STOP, plan["model"], request_content("route", d.job(g, old=0)))
    meta = get(rpc / "requests" / (STOP + ".json"))
    attempt = get(rpc / "attempts" / unknown)
    require(meta["phase"] == "practice" and meta["owner"] == MISSING and meta["cell"] == CELL)
    require((rpc / "requests" / (STOP + ".body")).read_bytes() == req.wire_bytes())
    for record in (meta, attempt):
        require(record["model"] == req.model and record["slot"] == STOP
                and record["payload_sha256"] == req.payload_sha256 and record["request_sha256"] == req.sha256)
    require(attempt["ordinal"] == 1 and attempt["http_status"] is None and not attempt["headers"]
            and attempt["network_error"] == attempt["provider"]["error"] == "TimeoutError"
            and attempt["raw_sha256"] == digest(b"") and attempt["retry_at_unix"] is None)
    forbidden = {get(f)["payload_sha256"] for f in (rpc / "requests").glob("*.json")}
    return plan, histories, audit, permitted, forbidden


def freeze(groups, histories, model):
    hashes, bare = {}, {}
    require(len(histories) == len(groups) == 31)
    for g, h in zip(groups, histories, strict=True):
        require(g["owner"] == h["owner"] != MISSING)
        for i in range(0, 32, 4):
            block = g["sequence"][i:i+4]
            require(sorted(r["arm"] for r in block) == sorted(d.ARMS))
            for r in block:
                req, fingerprint = trial.heldout(g, h, r, model)
                key = g["owner"], r["width"], r["changed"]
                require(bare.setdefault(key, fingerprint) == fingerprint and len(req.wire_bytes()) <= 32768)
                hashes[req.slot] = req.sha256
    require(len(hashes) == 992 and len(set(bare.values())) == len(bare) == 248)
    return dict(requests=hashes, histories=digest(canonical(histories)))


def run(folder, pin, adapter, replay=False):
    plan, histories, audit, allowed, forbidden = authenticate(folder / "before", pin)
    model = plan["model"]
    groups = [g for g in plan["groups"] if g["owner"] != MISSING]
    seen = set()

    def checkpoint(name, value):
        f = folder / "suite" / (name + ".json")
        if replay:
            require(f.read_bytes() == canonical(value) + b"\n")
        else:
            save_same(f, value)

    def checked(req):
        require(type(req) is Request and req.model == model and req.slot in allowed and req.slot not in seen
                and req.payload_sha256 not in forbidden and len(req.wire_bytes()) <= 32768)
        seen.add(req.slot)
        return adapter(req)

    checkpoint("allocation", plan)
    checkpoint("interruption", dict(unknown=STOP, owner=MISSING, pin=pin, prior=PRIOR_COUNT,
                                    pending_dependents=35, held_out_unavailable=32,
                                    unobserved_primary=3, planned_primary=96, unreported_usage=True))
    for g in groups[12:]:
        history = trial.learn(g, model, checked, audit)
        checkpoint(f"history-{g['owner']:02}", history)
        histories.append(history)
    frozen = freeze(groups, histories, model)
    checkpoint("freeze", frozen)
    rows = []
    for start in range(0, 32, 4):
        for g, h in zip(groups, histories, strict=True):
            for r in g["sequence"][start:start+4]:
                req, _ = trial.heldout(g, h, r, model)
                require(req.sha256 == frozen["requests"][req.slot])
                result = trial.action("route", req, checked, audit)
                row = dict(owner=g["owner"], slot=req.slot, result=result)
                checkpoint(req.slot, row)
                rows.append(row)
    skipped = {g["writing"]["awm_lm"] for g, h in zip(groups[12:], histories[12:], strict=True)
               if not any(a["delivered"] for a in h["old"])}
    require(allowed.keys() - seen == skipped and len(rows) == 992)
    require(len(audit) == len(set(x["slot"] for x in audit)) == len(seen) + 48)
    require(sum(len(x["physical_attempts"]) for x in audit) + 1 <= d.CAP)
    report = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("partial", report)
    return report


def verify(folder, pin):
    archive = NativeArchive(folder / "rpc")
    report = run(folder, pin, archive, replay=True)
    archive.complete()
    census(archive.root, archive.slots, archive.attempts)
    require(len(archive.attempts) + PRIOR_COUNT <= d.CAP)
    return report
