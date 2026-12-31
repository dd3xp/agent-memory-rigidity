"""Stateless evaluation with one immutable history per eight-session block."""
from functools import partial

from research.build_reuse import canonical, digest
from . import placement75_design as d
from .awm64_trial import learn
from .cross_model import save_same
from .durable_native import DurableNative, InfrastructurePause, NativeArchive, send
from .openness47_score import verify
from .price44_trial import decide
from .schedule_offers import require
from .structure72_split import census


class Transport(DurableNative):
    def __init__(self, root, plan, routes, keys, *, draw, pin, **options):
        require(d.qualify(plan, **draw, synthetic=False) == pin)
        self.pin = pin
        require(not plan["synthetic"] and set(routes) == set(keys) == {"google"})
        require(not root.exists() and not root.is_symlink())
        options.setdefault("sender", partial(send, timeout=900))
        super().__init__(root, d.slots(plan), routes, keys, **options)
        self.spent = self.completed = 0

    def retry_after(self, provider, headers, ordinal):
        if provider.get("error") == "http" and provider.get("status") in (429, 500, 502, 503, 504):
            return super().retry_after(provider, headers, ordinal)
        return None

    def _wait(self, kind, earliest, first):
        # Reserve one first attempt per remaining slot, including withheld slots.
        if self.spent >= d.PHYSICAL or self.spent - self.completed > d.PHYSICAL - d.LOGICAL:
            raise InfrastructurePause("Fixed retry budget reached")
        super()._wait(kind, earliest, first)
        self.spent += 1

    def __call__(self, req):
        require(type(req) is d.StudyRequest and req.kind == "google" and req.model == d.MODEL)
        require(len(req.wire_bytes()) <= 32768)
        reply = super().__call__(req)
        self.completed += 1
        return reply


def run(folder, plan, adapter, *, replay=False):
    def checkpoint(name, value):
        file = folder / "suite" / (name + ".json")
        if replay:
            require(file.read_bytes() == canonical(value) + b"\n")
        else:
            require(not file.exists())
            save_same(file, value)

    if isinstance(adapter, DurableNative):
        require(type(adapter) is Transport and not replay and digest(canonical(plan)) == adapter.pin)
        require(folder / "rpc" == adapter.root and adapter.completed == adapter.spent == 0)
    require(replay or not (folder / "suite").exists())
    payloads, ids, calls = set(), set(), set()
    allowed = d.slots(plan)

    def issue(req):
        require(req.model == d.MODEL and req.slot in allowed and req.slot not in calls)
        require(req.payload_sha256 not in payloads and len(req.wire_bytes()) <= 32768)
        calls.add(req.slot)
        payloads.add(req.payload_sha256)
        reply = adapter(req)
        require(reply.response_id and reply.response_id not in ids)
        ids.add(reply.response_id)
        return reply

    checkpoint("allocation", plan)
    histories, audit, rows = [], [], []
    for group in plan["groups"]:
        history = learn(group, d.MODEL, issue, audit)
        checkpoint(f"history-{group['owner']:03}", history)
        histories.append(history)
    require(len(audit) == d.ACQUISITION)
    lock, work = d.freeze(plan, histories)
    checkpoint("freeze", lock)
    for owner, cell, request in work:
        require(lock["requests"][request.slot] == request.sha256)
        result = decide(issue, request, audit)
        verify(result, request.content["job"])
        row = dict(slot=request.slot, owner=owner, cell=cell, result=result)
        checkpoint(request.slot, row)
        rows.append(row)
    require(len(calls) == len(audit) == d.LOGICAL-len(lock["withheld"]))
    require(set(allowed)-calls == set(lock["withheld"]))
    require(0 <= sum(len(c["physical_attempts"])-1 for c in audit) <= d.PHYSICAL-d.LOGICAL)
    report = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", report)
    return report


def replay_closed(folder, plan):
    archive = NativeArchive(folder / "rpc")
    out = run(folder, plan, archive, replay=True)
    archive.complete()
    census(archive.root, archive.slots, archive.attempts)
    require({p.name for p in (archive.root / "results").iterdir()} == {s+".json" for s in archive.slots})
    return out
