"""One frozen transfer panel. Any unknown ends the batch without a substitute."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from . import distant49_design as original
from .cross_model import save_same
from .distant49_trial import acquire, decide, scripted
from .transfer50_design import ATTEMPT_CAP, CAP, STUDY, lock
from .transfer50_score import summarize


def bounded_sender(send):
    count = 0

    def guarded(url, body, key, kind):
        nonlocal count
        config = json.loads(body)["generationConfig"]
        if (kind != "google" or len(body) > original.BODY_BOUND or config["maxOutputTokens"] != 8192
                or config["thinkingConfig"]["thinkingLevel"] != "HIGH"):
            raise ValueError("Transfer request outside the registered budget")
        if count >= ATTEMPT_CAP:
            raise RuntimeError("Physical cap reached")
        count += 1
        return send(url, body, key, kind)

    return guarded


def execute(folder, plan, adapter, histories, allocation, previous_slots, pin, *, prior_ids=(),
            replay=False):
    requests, expected = lock(plan, histories, allocation, previous_slots)
    if canonical(pin) != canonical(expected):
        raise ValueError("Frozen inputs differ")
    if replay:
        if not folder.is_dir():
            raise ValueError("Missing checkpoints")
    else:
        folder.mkdir(parents=True, exist_ok=False)

    def evidence(name, obj):
        path = folder / name
        if replay:
            if canonical(json.loads(path.read_bytes())) != canonical(obj):
                raise ValueError("Transfer checkpoint differs")
        else:
            save_same(path, obj)

    evidence("locked.json", expected)
    allowed = original.allowed_slots(plan)
    arms = original.assign(plan, allocation)
    used, audit, rows = set(prior_ids), [], []
    for slot, req in requests.items():
        if (req.model != original.SOURCE or req.slot != slot or req.memory
                or req.sha256 != expected["hashes"][slot] or allowed[slot]["phase"] != "evaluation"):
            raise ValueError("Unexpected exposure")
        action = decide(adapter, req, audit)
        call = audit[-1]
        if (not call["physical_attempts"] or not call["response_id"] or call["response_id"] in used
                or call["request_sha256"] != expected["hashes"][slot] or call["slot"] != slot):
            raise ValueError("Repeated or unbound response")
        used.add(call["response_id"])
        call.update(allowed[slot])
        row = dict(slot=slot, owner=call["block"], arm=arms[slot], position=call["position"],
                   width=call["width"], scene=call["scene"], changed=call["changed"], outcome=action)
        evidence(slot+".json", row)
        rows.append(row)
    if len(audit) != CAP or len(rows) != CAP:
        raise ValueError("Incomplete transfer")
    return dict(study=STUDY, rows=rows), audit


def fixture(plan):
    groups = plan["schedule"]
    histories = [acquire(g, scripted)[0] for g in groups[:9]]
    for h in histories[-3:]:
        h["note"] = None
    previous = [slot for g, n in zip(groups, [3]*9+[2, 2, 1]) for slot in g["acquisition"][:n]]
    allocation = [0, 1, 1, 0]*48
    _, pin = lock(plan, histories, allocation, previous)
    return histories, allocation, previous, pin


def qualify(plan):
    inputs = fixture(plan)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"suite"
        first = execute(folder, plan, scripted, *inputs)
        replay = execute(folder, plan, scripted, *inputs, replay=True)
        count = len(list(folder.glob("*.json")))
    report, audit = first
    scores = summarize(plan, *inputs, report["rows"])
    if (first != replay or count != CAP+1 or not scores["complete"] or scores["pairs"] != 48
            or any(c["procedure"]["old"] != 6 or c["facts"]["optimal"] != 6 or
                   c["paired"]["total"] != 72*int(c["changed"]) for c in scores["cells"])):
        raise ValueError("Bad scripted reconstruction")
    return dict(synthetic_only=True, model_calls=0, scripted_test_slots=CAP, scripted_pairs=48,
                acquisition_requests_in_transfer=0, immutable_replay=True, checkpoints=count,
                audit_sha256=digest(canonical(audit)), score_sha256=digest(canonical(scores)))
