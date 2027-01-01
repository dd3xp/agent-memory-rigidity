"""Read both interrupted stores and admit only independent, unsent v75 work.

The second store starts at 211. Its final send (511) was the first practice
for history 171. No later job may treat it as a practice with an empty answer.
"""
from collections import Counter

from research.build_reuse import canonical, digest
from rigidity_benchmark import placement75_resume as first
from rigidity_benchmark import placement75_design as d
from rigidity_benchmark import placement75_score as score
from rigidity_benchmark import placement75_trial as trial
from rigidity_benchmark.durable_native import NativeArchive, normalize
from rigidity_benchmark.native_codec import attempt_projection
from rigidity_benchmark.schedule_offers import require
from rigidity_benchmark.structure72_split import census, file_digest, get

GAP = "formal-0511"
OWNER = 171
SPENT = 510
GAPS = {first.OWNER: first.GAP, OWNER: GAP}
UNSENT = ("formal-0210", "formal-0512", "formal-0513")


def partition(plan):
    _, withheld, suffix = first.partition(plan)
    g = plan["groups"][OWNER - 1]
    require(g["owner"] == OWNER and g["practice"] == [GAP, UNSENT[1]])
    require(g["writing"]["procedure"] == UNSENT[2])
    middle = {f"formal-{i:04}" for i in range(211, 511)}
    skip = withheld | set(UNSENT) | {row["slot"] for row in g["sequence"]}
    allowed = {slot: meta for slot, meta in suffix.items() if slot not in middle | skip | {GAP}}
    require(len(skip) == 19 and len(allowed) == 2287 and min(allowed) == "formal-0514")
    require(len(allowed) + len(skip) + SPENT == d.LOGICAL)
    return middle, skip, allowed


def _disconnected(root, req):
    name = GAP + ".attempt-1.json"
    p = root / "attempts" / name
    meta = get(p)
    spec = get(root / "requests" / (GAP + ".json"))
    require(not (root / "results" / (GAP + ".json")).exists())
    require(req.slot == GAP and spec["phase"] == "practice" and spec["owner"] == OWNER)
    require((root / "requests" / (GAP + ".body")).read_bytes() == req.wire_bytes())
    require(spec["content_sha256"] == req.content_sha256 and spec["effort_requested"] == "high")
    require(spec["path"] == req.path and meta["raw_response"] == p.with_suffix(".response").name)
    for item in (spec, meta):
        require(item["slot"] == GAP and item["kind"] == "google" and item["model"] == req.model)
        require(item["request_sha256"] == req.sha256 and item["payload_sha256"] == req.payload_sha256)
    require(meta["ordinal"] == 1 and meta["http_status"] is None and not meta["headers"])
    require(meta["network_error"] == "RemoteDisconnected" and meta["retry_at_unix"] is None)
    require(meta["raw_sha256"] == digest(b"") and meta["completed_unix"] >= meta["started_unix"])
    provider = normalize("google", None, {}, b"", "RemoteDisconnected")
    require(provider == meta["provider"])
    return dict(slot=GAP, model=req.model, status="delivery_unknown", response_id=None,
                request_sha256=req.sha256, content_sha256=req.content_sha256,
                payload_sha256=req.payload_sha256, reported_effort=None,
                physical_attempts=[attempt_projection(provider, digest(p.read_bytes()))])


def authenticate(before, middle, plan, pins):
    """Reproduce practice requests against immutable receipts, including each unanswered intent."""
    histories, audit = first.authenticate(before, plan, pins[0])
    require(file_digest(middle) == pins[1])
    past, _, _ = partition(plan)
    _, omitted, _ = first.partition(plan)
    require(get(middle / "suite/boundary.json") ==
            dict(sha256=pins[0], unknown=first.GAP, withheld=sorted(omitted)))
    root = middle / "rpc"
    require({p.name for p in (root / "results").iterdir()} == {s + ".json" for s in past})
    archive = NativeArchive(root)
    prior = set()
    for g in plan["groups"][first.OWNER:OWNER - 1]:
        h = trial.learn(g, d.MODEL, archive, audit)
        name = f"history-{g['owner']:03}.json"
        require(get(middle / "suite" / name) == h)
        histories.append(h)
        prior.add(name)
    require({p.name for p in (middle / "suite").iterdir()} == prior | {"boundary.json"})

    class Disconnected(Exception):
        pass

    def loss(req):
        audit.append(_disconnected(root, req))
        raise Disconnected

    try:
        trial.learn(plan["groups"][OWNER - 1], d.MODEL, loss, audit)
    except Disconnected:
        histories.append(dict(owner=OWNER, old=[], missing_practice=GAP, writing="withheld"))
    else:
        raise ValueError("An unknown practice cannot produce an answer")
    require(archive.slots == past and len(archive.attempts) == len(past))
    census(root, past | {GAP}, archive.attempts | {GAP + ".attempt-1.json"})
    require(len(histories) == OWNER and len(audit) == SPENT)
    require([a["slot"] for a in audit] == [f"formal-{n:04}" for n in range(1, 512) if n != 210])
    require(sum(len(a["physical_attempts"]) for a in audit) == SPENT)
    return histories, audit


def missing_practice(history):
    owner = history["owner"]
    gap = GAPS[owner]
    require(history["missing_practice"] == gap and history["writing"] == "withheld")
    require(len(history["old"]) == int(owner == first.OWNER))
    return gap


def freeze(plan, histories):
    # Match the original freeze for each intact history. No substitute for the lost practice.
    withheld, roster, work = [], [], []
    for group, history in zip(plan["groups"], histories, strict=True):
        require(group["owner"] == history["owner"])
        if history["owner"] in GAPS:
            info = dict(eligible=False, incomplete=missing_practice(history))
        else:
            info = d.eligibility(group, history)
        roster.append(info)
        if not info["eligible"]:
            withheld.extend(item["slot"] for item in group["sequence"])
            continue
        menus = {price: d.build_cells(group, history, price) for price in d.PRICES}
        for item in group["sequence"]:
            price, arm, pos = item["cell"]
            content = menus[price][arm, pos]
            note, = (x["material"] for x in content["saved_experience"] if "material" in x)
            require(note == history["notes"][arm])
            req = d.StudyRequest(item["slot"], d.MODEL, content)
            work.append((history["owner"], item["cell"], req))
    require(len(work) + len(withheld) == 2048 and len(withheld) >= 16)
    require(all(len(r.wire_bytes()) <= 32768 for _, _, r in work))
    require(len({r.payload_sha256 for _, _, r in work}) == len(work))
    lock = dict(histories=digest(canonical(histories)), availability=roster, withheld=withheld,
                requests={r.slot: r.sha256 for _, _, r in work}, unsent=list(UNSENT))
    return lock, work


def run(before, middle, folder, plan, pins, adapter, *, replay=False):
    def checkpoint(name, value):
        file = folder / "suite" / (name + ".json")
        if replay:
            require(file.read_bytes() == canonical(value) + b"\n")
        else:
            require(not file.exists())
            trial.save_same(file, value)

    histories, audit = authenticate(before, middle, plan, pins)
    _, skip, allowed = partition(plan)
    if replay:
        require(type(adapter) is NativeArchive and adapter.root == folder / "rpc")
    else:
        require(type(adapter) is trial.Transport and digest(canonical(plan)) == adapter.pin)
        require(folder / "rpc" == adapter.root and adapter.completed == adapter.spent == 0)
        adapter.allowed = allowed
        # Both counters carry paid attempts. Unknown deliveries are charged once each.
        adapter.spent = adapter.completed = SPENT
    require(replay or not (folder / "suite").exists())
    payloads = {a["payload_sha256"] for a in audit}
    ids = {a["response_id"] for a in audit if a["response_id"]}
    calls = set()
    require(len(ids) == SPENT - len(GAPS) and len(payloads) == SPENT)
    require(len(histories) == OWNER and len(audit) == SPENT)

    def issue(req):
        require(type(req) is d.StudyRequest and req.model == d.MODEL and req.slot in allowed and req.slot not in calls)
        require(req.payload_sha256 not in payloads and len(req.wire_bytes()) <= 32768)
        calls.add(req.slot)
        payloads.add(req.payload_sha256)
        reply = adapter(req)
        require(reply.response_id and reply.response_id not in ids)
        ids.add(reply.response_id)
        return reply

    checkpoint("boundary", dict(stores=list(pins), unknown=list(GAPS.values()), withheld=sorted(skip)))
    rows = []
    for group in plan["groups"][OWNER:]:
        history = trial.learn(group, d.MODEL, issue, audit)
        checkpoint(f"history-{group['owner']:03}", history)
        histories.append(history)
    require(len(audit) == d.ACQUISITION - len(UNSENT))
    lock, work = freeze(plan, histories)
    checkpoint("freeze", lock)
    for owner, cell, request in work:
        require(lock["requests"][request.slot] == request.sha256)
        result = trial.decide(issue, request, audit)
        trial.verify(result, request.content["job"])
        row = dict(slot=request.slot, owner=owner, cell=cell, result=result)
        checkpoint(request.slot, row)
        rows.append(row)
    require(len(calls) + SPENT == len(audit) == d.LOGICAL - len(lock["withheld"]) - len(UNSENT))
    require(set(allowed)-calls == set(lock["withheld"]) - skip)
    require(0 <= sum(len(c["physical_attempts"])-1 for c in audit) <= d.PHYSICAL-d.LOGICAL)
    report = dict(histories=histories, rows=rows, audit=audit)
    checkpoint("complete", report)
    return report


def replay_closed(before, middle, folder, plan, pins):
    archive = NativeArchive(folder / "rpc")
    out = run(before, middle, folder, plan, pins, archive, replay=True)
    archive.complete()
    census(archive.root, archive.slots, archive.attempts)
    require({p.name for p in (archive.root / "results").iterdir()} == {s+".json" for s in archive.slots})
    return out


def summarize(plan, report):
    require(plan["study"] == d.STUDY and plan["model"] == d.MODEL)
    roster = {x["slot"]: x for x in report["rows"]}
    require(len(roster) == len(report["rows"]))
    panels, omitted, coverage = [], [], Counter()
    for g, h in zip(plan["groups"], report["histories"], strict=True):
        require(g["owner"] == h["owner"])
        if g["owner"] in GAPS:
            gap = missing_practice(h)
            for index, action in enumerate(h["old"]):
                trial.verify(action, d.scene.task(g, old=index))
                coverage["successful_practices"] += int(action["delivered"])
            coverage["unknown_practices"] += 1
            tail = g["practice"][g["practice"].index(gap) + 1:]
            coverage["withheld_practices"] += len(tail)
            coverage["withheld_writes"] += 1
            omitted.extend(tail)
            omitted.append(g["writing"]["procedure"])
            omitted.extend(r["slot"] for r in g["sequence"])
            panels.append(None)
            continue
        status = d.eligibility(g, h)
        coverage["written"] += int(status["written"])
        coverage["successful_practices"] += status["successes"]
        if not status["eligible"]:
            omitted.extend(r["slot"] for r in g["sequence"])
            panels.append(None)
            continue
        panel = {}
        for r in g["sequence"]:
            row = roster.pop(r["slot"])
            require(row["owner"] == g["owner"] and row["cell"] == r["cell"])
            price, arm, pos = r["cell"]
            flip = d.PRICES[price]
            job = d.scene.task(g, item=dict(width=2, changed=flip))
            panel[price, arm, pos] = score._decision(g, job, flip, row["result"])
        panels.append(panel)
    require(not roster and [a["slot"] for a in report["audit"] if a.get("status") == "delivery_unknown"] == list(GAPS.values()))
    return dict(study=d.STUDY, synthetic=plan["synthetic"], coverage=dict(coverage),
                usage=score._accounting(report["audit"], d.slots(plan), omitted), **score.evaluate(panels))
