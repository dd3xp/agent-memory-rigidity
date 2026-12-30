"""Offline proof for a reviewed Responses stream that explicitly refused service."""
import json
from hashlib import sha256

from .native_codec import blank_usage


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate event key")
    return obj


def _events(raw):
    events = []
    for part in raw.replace(b"\r\n", b"\n").strip().split(b"\n\n"):
        if part == b": keep-alive":
            continue
        name, data = part.splitlines()
        if not data.startswith(b"data: "):
            raise ValueError("Unexpected frame")
        item = json.loads(data[6:], object_pairs_hook=unique)
        if name != b"event: " + item["type"].encode() or item["sequence_number"] != len(events):
            raise ValueError("Inconsistent event order")
        events.append(item)
    return events


def _delay(raw, model):
    events = _events(raw)
    if [e["type"] for e in events] != [
        "response.created", "response.in_progress", "response.metadata", "error", "response.failed"
    ]:
        return None
    identity = events[2]["response_id"]
    if not isinstance(identity, str) or not identity:
        return None
    for index, status in ((0, "in_progress"), (1, "in_progress"), (4, "failed")):
        response = events[index]["response"]
        if (response["id"] != identity or response["model"] != model or
                response["status"] != status or response["reasoning"]["effort"] != "high" or
                response["output"] != [] or response.get("usage") is not None or
                response.get("incomplete_details") or (index != 4 and response.get("error"))):
            return None
    error = events[3]["error"]
    if (events[4]["response"]["error"] != error or error["code"] != "server_is_overloaded" or
            error["type"] != "service_unavailable_error"):
        return None
    headers = error["headers"]
    seconds = headers["retry-after"]
    if not isinstance(seconds, str) or not seconds.isascii() or not seconds.isdecimal():
        return None
    delay = int(seconds)
    if not 0 < delay < 604800 or headers["retry-after-ms"] != str(1000 * delay):
        return None
    return delay


def reviewed_deadline(root, meta):
    """Allow only separately reviewed receipt hashes. Keep the signed-off file intact."""
    proof = root / "reviewed-overloads-v1.json"
    if not proof.is_file():
        return None
    try:
        name = f"{meta['slot']}.attempt-{meta['ordinal']}"
        if (not name.startswith("formal-") or not meta["slot"][7:].isascii() or
                not meta["slot"][7:].isdigit() or meta["ordinal"] != 1 or
                meta["kind"] != "responses" or meta["http_status"] != 200 or
                meta["network_error"] is not None or meta["retry_at_unix"] is not None or
                meta["provider"] != {"error": "error", "usage": blank_usage()} or
                meta["headers"] != {"Content-Type": "text/event-stream"} or
                meta["raw_response"] != name + ".response"):
            return None
        approved = json.loads(proof.read_bytes(), object_pairs_hook=unique)
        base = root / "attempts"
        original = (base / (name + ".json")).read_bytes()
        if (approved.get(name) != sha256(original).hexdigest() or
                json.loads(original, object_pairs_hook=unique) != meta):
            return None
        intent = json.loads((base / (name + ".started")).read_bytes(), object_pairs_hook=unique)
        if any(intent[k] != meta[k] for k in ("model", "slot", "ordinal", "payload_sha256", "request_sha256")):
            return None
        raw = (base / meta["raw_response"]).read_bytes()
        body = (root / "requests" / (meta["slot"] + ".body")).read_bytes()
        if sha256(raw).hexdigest() != meta["raw_sha256"] or sha256(body).hexdigest() != meta["payload_sha256"]:
            return None
        seconds = _delay(raw, meta["model"])
        if seconds is not None:
            return meta["completed_unix"] + seconds + 1
    except (KeyError, IndexError, TypeError, ValueError, OSError, AttributeError):
        return None
    return None
