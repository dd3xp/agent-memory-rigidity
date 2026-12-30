"""Offline reconciliation of v73's explicitly failed workflow writer.

No network paths. A blocked writer supplies no note. Its original attempt stays
in the cost ledger and its original request can never go to the live adapter.
"""
from hashlib import sha256
import json

from . import replanning73_design as design
from . import replanning73_trial as trial
from .durable_native import NativeArchive
from .native_codec import attempt_projection, blank_usage
from .runner import Reply
from .schedule_offers import require
from .stream_overload import _events, unique
from .structure72_split import census

WRITER_CELL = "l56-rollup"
WRITER_SLOT = "formal-0066"
WRITER_OWNER = 22


def blocked_identity(raw, model):
    events = _events(raw)
    require([event["type"] for event in events] == [
        "response.created", "response.in_progress", "response.metadata", "error", "response.failed"
    ])
    identity = events[2]["response_id"]
    require(isinstance(identity, str) and identity and model == "gpt-5.6-luna")
    for index, status in [(0, "in_progress"), (1, "in_progress"), (4, "failed")]:
        state = events[index]["response"]
        require(state["id"] == identity and state["model"] == model)
        require(state["status"] == status and state["reasoning"]["effort"] == "high")
        require(state["output"] == [] and state.get("usage") is None and not state.get("incomplete_details"))
        require(index == 4 or not state.get("error"))
    refusal = dict(type="invalid_request_error", code="invalid_request_error",
                   message="Request blocked.", param=None)
    require(events[3]["error"] == events[4]["response"]["error"] == refusal)
    return identity


def blocked_writer(rpc, request, receipt_sha):
    """Require one reviewed, byte-bound attempt with no result file or later attempt."""
    require(request.slot == WRITER_SLOT and request.content["operation"] == "save_workflow_memory")
    require(request.kind == "responses" and request.model == "gpt-5.6-luna")
    stem = WRITER_SLOT + ".attempt-1"
    folder = rpc / "attempts"
    require({p.name for p in folder.glob(WRITER_SLOT + ".*")} ==
            {stem + ext for ext in (".started", ".json", ".response")})
    require(not (rpc / "results" / (WRITER_SLOT + ".json")).exists())
    receipt = (folder / (stem + ".json")).read_bytes()
    require(sha256(receipt).hexdigest() == receipt_sha)
    meta = json.loads(receipt, object_pairs_hook=unique)
    intent = json.loads((folder / (stem + ".started")).read_bytes(), object_pairs_hook=unique)
    body = (rpc / "requests" / (WRITER_SLOT + ".body")).read_bytes()
    spec = json.loads((rpc / "requests" / (WRITER_SLOT + ".json")).read_bytes(), object_pairs_hook=unique)
    require(spec == dict(slot=WRITER_SLOT, owner=WRITER_OWNER, cell=WRITER_CELL, phase="write",
                         model=request.model, kind=request.kind, path=request.path, effort_requested="high",
                         payload_sha256=request.payload_sha256, content_sha256=request.content_sha256,
                         request_sha256=request.sha256))
    require(body == request.wire_bytes() and sha256(body).hexdigest() == request.payload_sha256)
    for key in ("model", "slot", "request_sha256", "payload_sha256"):
        require(meta[key] == intent[key] == spec[key])
    require(intent["ordinal"] == meta["ordinal"] == 1 and meta["http_status"] == 200)
    require(meta["kind"] == request.kind and meta["network_error"] is None and meta["retry_at_unix"] is None)
    require(meta["headers"] == {"Content-Type": "text/event-stream"} and meta["raw_response"] == stem + ".response")
    raw = (folder / meta["raw_response"]).read_bytes()
    require(sha256(raw).hexdigest() == meta["raw_sha256"])
    require(request.decode_response(request.kind, raw) == meta["provider"] ==
            {"error": "error", "usage": blank_usage()})
    identity = blocked_identity(raw, request.model)
    # The physical projection keeps the original parser's 'error'. The frozen
    # writer accepts 'blocked' at the logical level and does not create a note.
    attempt = attempt_projection(meta["provider"], receipt_sha)
    return Reply(request.model, "blocked", None, (attempt,), identity, "high")


def verify_with_blocked_writer(folder, receipt_sha):
    plan = design.build(WRITER_CELL)
    design.qualify(plan)
    rpc = folder / "rpc"
    archive = NativeArchive(rpc)
    blocked = set()

    def replay(request):
        if request.slot != WRITER_SLOT:
            return archive(request)
        require(not blocked)
        reply = blocked_writer(rpc, request, receipt_sha)
        blocked.add(request.slot)
        return reply

    report = trial.run(folder, plan, replay, replay=True)
    require(blocked == {WRITER_SLOT} and archive.slots == set(design.slots(plan)) - blocked)
    require({p.name for p in (rpc / "results").iterdir()} == {s + ".json" for s in archive.slots})
    census(rpc, archive.slots | blocked, archive.attempts | {WRITER_SLOT + ".attempt-1.json"})
    writer = [x for x in report["audit"] if x["slot"] == WRITER_SLOT]
    require(len(writer) == 1 and writer[0]["status"] == "blocked")
    require(report["histories"][WRITER_OWNER - 1]["notes"]["procedure"] is None)
    require(len(report["histories"]) == design.N and len(report["rows"]) == design.N * len(design.CONDITIONS))
    return report
