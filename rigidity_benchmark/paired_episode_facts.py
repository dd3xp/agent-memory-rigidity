"""No-send control for separating a written procedure from old episode facts.

The four wire bodies form a square. Two corners reproduce the cleared and
note-only views of an existing withheld world. The two new corners expose
the author's exact old task records, with and without the unchanged note.
The new requests are for local checks only. No transport or slot allocation.
"""
from collections import Counter
from copy import deepcopy
import json

from research.build_reuse import canonical
from .compvis32_design import BODY_BOUND, SOURCE
from .diversity_syntax import OrderRequest
from .receipt_visibility_control import HIDDEN
from .split_learning import _witness
from .split_release import PAIRS


def _packet(req):
    body = json.loads(req.wire_bytes())
    data = json.loads(body["contents"][0]["parts"][0]["text"])
    if (req.model != SOURCE or body["generationConfig"]["maxOutputTokens"] != 8192
            or body["generationConfig"]["thinkingConfig"]["thinkingLevel"] != "HIGH"
            or canonical(data) != canonical(req.content) or canonical(body) != req.wire_bytes()
            or len(req.wire_bytes()) > BODY_BOUND):
        raise ValueError("Different native interface or budget")
    return body, data


def _remove(req, field):
    body, data = _packet(req)
    if field == "historical_facts":
        data[field] = []
    else:
        del data[field]
    body["contents"][0]["parts"][0]["text"] = canonical(data).decode("utf8")
    return canonical(body)


def paired_facts(off, with_note, history, source):
    """Retain both old episodes including failures. Withhold both failed args."""
    _, data = _packet(off)
    _, old = _packet(with_note)
    facts, note = history["facts"], history["note"]
    receipts = data["actual_tool_receipts"]
    if (len(facts) != 2 or type(note) is not str or not note.strip()
            or type(source) is not int or source not in range(4)
            or {pair for _, pair in _witness(facts)} != {PAIRS[source]}):
        raise ValueError("Both original episodes, valid note and delivered source required")
    if (data["historical_facts"] or "saved_experience" in data
            or old.get("saved_experience") != note or _remove(with_note, "saved_experience") != off.wire_bytes()
            or data["state"]["recipe"] != HIDDEN+"|"+HIDDEN
            or data["state"]["actions_left"] != 16 or data["decisions_left"] != 1
            or receipts[2]["action"][1:] != [HIDDEN, HIDDEN] or data["prepublication_check"] != "mismatch"):
        raise ValueError("Mismatched scene, history, display or failure")
    facts_only, augmented = [
        OrderRequest(req.slot, SOURCE, dict(deepcopy(req.content), historical_facts=deepcopy(facts)))
        for req in (off, with_note)]
    if (_remove(facts_only, "historical_facts") != off.wire_bytes()
            or _remove(augmented, "historical_facts") != with_note.wire_bytes()
            or _remove(augmented, "saved_experience") != facts_only.wire_bytes()
            or any(canonical(_packet(req)[1]["historical_facts"]) != canonical(facts)
                   for req in (facts_only, augmented))):
        raise ValueError("An unintended part of the observation changed")
    return facts_only, augmented


def check(plan, histories, requests):
    """Require all six existing slots in each eligible world, without scoring them."""
    histories = {h["owner"]: h for h in histories}
    totals = Counter()
    seen = set()
    for panel in plan["schedule"]:
        sequence = panel["sequence"]
        if not any(item["slot"] in requests for item in sequence):
            continue
        if len(sequence) != 48 or not all(item["slot"] in requests for item in sequence):
            raise ValueError("Missing world")
        totals["panels"] += 1
        for i in range(0, 48, 6):
            group = sequence[i:i+6]
            frame = {(r["arm"], r["visible"]): r for r in group}
            if (set(frame) != {(a, b) for a in ("current", "stale", "off") for b in (True, False)}
                    or len({(r["scene"], r["side"], r["target"]) for r in group}) != 1):
                raise ValueError("Mixed goals or incomplete assigned history")
            seen.update(r["slot"] for r in group)
            base = requests[frame["off", False]["slot"]]
            totals["worlds"] += 1
            for role in ("current", "stale"):
                item = frame[role, False]
                author = item["writer"]
                source = item["target"] if role == "current" else item["incumbent"] ^ 3
                if tuple(plan["acquisition"][author-1]["lesson"]["orders"]) != PAIRS[source]:
                    raise ValueError("Changed writer role")
                pair = paired_facts(base, requests[item["slot"]], histories[author], source)
                totals[role+"_pairs"] += 1
                totals["native_packets"] += len(pair)
    if seen != set(requests):
        raise ValueError("Unexpected request")
    return dict(offline=True, model_calls=0, **totals)
