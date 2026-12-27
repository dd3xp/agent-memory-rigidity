"""Seventeen independent order choices with all charges and two real event views."""
from copy import deepcopy
import json

from research.build_reuse import canonical
from .distant_jobs import NAMES
from .native_tools import _native_calls
from .price44_request import PRICED, remember as original_remember
from .record_semantics import materialize
from .rollup43_request import ORDERS, SOURCE, RollupRequest, valid_note
from .rollup_geometry import ORDERS as CONTRACTS


RULES = dict(PRICED, job="Publish one aggregate for the 17 listed streams. Choose one processing order per stream.",
             price="Pay all 17 listed charges for the chosen orders, including those contributing zero. "
                   "Meet both acceptance conditions first. Among accepted plans minimize total price.")


def parse(args):
    if not isinstance(args, dict) or set(args) != set(NAMES) or any(x not in ORDERS for x in args.values()):
        raise ValueError("One valid order per stream required")
    return "".join(str(ORDERS.index(args[n])) for n in NAMES)


class DistantRequest(RollupRequest):
    def wire_bytes(self):
        body = json.loads(super().wire_bytes())
        if not self.memory:
            declaration, = body["tools"][0]["functionDeclarations"]
            fields = {n: dict(type="string", enum=list(ORDERS)) for n in NAMES}
            declaration.update(description="Process all 17 streams and publish the totals.",
                               parameters=dict(type="object", properties=fields, required=list(NAMES)))
        return canonical(body)

    def decode_response(self, kind, raw):
        decoded = super().decode_response(kind, raw)
        info = decoded.get("native_tool")
        if self.memory or not info:
            return decoded
        # Never carry a seven-row acceptance through the wider boundary.
        info.update(accepted=False)
        info.pop("name", None)
        decoded["response"] = None
        if info["calls"] != 1 or info["text_present"]:
            return decoded
        try:
            calls, _ = _native_calls(kind, raw)
            call, = calls
            if call["name"] != "publish_rollup":
                return decoded
            parse(call["args"])
        except (KeyError, IndexError, AttributeError, ValueError, TypeError):
            return decoded
        info.update(accepted=True, name="publish_rollup")
        decoded["response"] = canonical(call["args"]).decode("utf8")
        return decoded


def submit(slot, job, *, previous=None, facts=None, note=None):
    if sorted(r["stream"] for r in job["streams"]) != list(NAMES):
        raise ValueError("Wrong stream roster")
    data = dict(operation="publish_rollup", rules=deepcopy(RULES), job=deepcopy(job))
    if previous is not None:
        if facts is not None or note is not None:
            raise ValueError("Acquisition cannot receive held-out exposures")
        data["previous_receipt"] = deepcopy(previous)
    if facts is not None:
        if len(facts) != 2 or any(set(v) != {"job", "accepted", "cost", "totals"} for v in facts):
            raise ValueError("Historical facts mismatch")
        data["historical_facts"] = deepcopy(facts)
    if note is not None:
        if facts is None or not valid_note(dict(workflow=note)):
            raise ValueError("Only add valid saved experience to common facts")
        data["saved_experience"] = note
    return DistantRequest(slot, SOURCE, data)


def remember(slot, episodes):
    if len(episodes) != 2:
        raise ValueError("Need both original receipts")
    data = original_remember(slot, episodes).content
    data["task_rules"] = {k: v for k, v in RULES.items() if k != "action"}
    return DistantRequest(slot, SOURCE, data)


def released(key, row, bit):
    value = row[key]
    if type(value) is not int or value <= 0:
        raise ValueError("Invalid positive record value")
    base = dict(id=row["stream"], visible=True, value=value)
    update = dict(base, visible=False, value=0)
    view = materialize([base], [update], CONTRACTS[bit])
    return sum(x["value"] for x in view)


def execute(job, bits, status):
    if bits is None:
        if status not in ("blocked", "output_limit", "invalid"):
            raise ValueError("Unresolved decision")
        return dict(plan=None, totals=None, delivered=False, status=status, operations=0, charges={}, cost=0)
    rows = sorted(job["streams"], key=lambda r: r["stream"])
    if (status != "submitted" or not isinstance(bits, str) or len(bits) != len(NAMES)
            or set(bits)-{"0", "1"} or [r["stream"] for r in rows] != list(NAMES)):
        raise ValueError("Malformed decision or job")
    pairs = list(zip(rows, bits, strict=True))
    totals = {k: sum(released(k, r, x) for r, x in pairs) for k in ("amount", "volume")}
    charges = {r["stream"]: r["prices"][ORDERS[int(x)]] for r, x in pairs}
    if not all(type(v) is int and 1 <= v <= 7 for v in charges.values()):
        raise ValueError("Invalid price")
    delivered = (totals["amount"] == job["target"] and
                 abs(totals["volume"]-job["center"]) <= job["tolerance"])
    return dict(plan=bits, totals=totals, delivered=delivered, status=status, operations=len(bits),
                charges=charges, cost=sum(charges.values()))


def decide(request, reply, args):
    if reply.status == "completed":
        try:
            bits = parse(args)
        except ValueError:
            status, bits = "invalid", None
        else:
            status = "submitted"
    else:
        status = {"blocked": "blocked", "invalid_tool": "invalid", "output_limit": "output_limit"}.get(reply.status)
        bits = None
    return execute(request.content["job"], bits, status)
