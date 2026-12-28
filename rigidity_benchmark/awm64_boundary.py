"""Check intervention boundaries after native replay. Return only group counts."""

import json

from research.build_reuse import canonical, digest
from . import awm64_fee as fee
from .awm64_design import ARMS, MENUS, MODELS
from .awm64_trial import heldout
from .practice_fees import LABELS
from .schedule_offers import require


def _masked(req, note, drop):
    raw = req.wire_bytes()
    body = json.loads(raw)
    part = body["contents"][0]["parts"][0]
    packet = json.loads(part["text"])
    require(raw == canonical(body) and canonical(packet).decode() == part["text"])
    require(("saved_experience" in packet) == (note is not None))
    require(packet.get("saved_experience") == note)
    job = packet["job"]
    if drop == "fees":
        require(len(job["services_per_ticket"]) == 2)
        for service in job["services_per_ticket"]:
            service.pop("price")
    else:
        require(drop in ("volume", "prices") and len(job["streams"]) == 7)
        for stream in job["streams"]:
            stream.pop(drop)
    part["text"] = canonical(packet).decode()
    return digest(canonical(body))


def _match(groups, key, label, required, signature):
    saved, labels = groups.setdefault(key, (signature, set()))
    require(signature == saved and label in required and label not in labels)
    labels.add(label)


def _audit(report):
    bound = {row["slot"]: row["request_sha256"] for row in report["audit"]}
    require(len(bound) == len(report["audit"]))
    return bound


def fee_boundary(groups, report):
    """Check both possible continuations, even when only one had a real request."""
    matched, bound = {}, _audit(report)
    rows = {row["slot"]: row["result"] for row in report["rows"]}
    require(len(groups) == 8 and len(rows) == len(report["rows"]) == 80)
    for g, history in zip(groups, report["histories"], strict=True):
        require(history["owner"] == g["owner"])
        for r in g["sequence"]:
            require(tuple(r["fees"]) == MENUS[r["menu"]] and r["arm"] in ARMS[:2])
            facts, note = fee.inputs(g, history, r)
            require(note == (history["note"] if r["arm"] == "procedure" else None))
            actual = rows.pop(r["visits"][0])["service"]
            for state in (None, *LABELS):
                req = fee.request(g, r, state, facts, note)
                menu = req.content["job"]["services_per_ticket"]
                require({x["service"]: x["price"] for x in menu} == dict(zip(LABELS, r["fees"])))
                if state is None or state == actual:
                    require(bound[req.slot] == req.sha256)
                key = (g["owner"], r["arm"], state)
                _match(matched, key, r["menu"], MENUS, _masked(req, note, "fees"))
    require(not rows and len(matched) == 48 and all(labels == set(MENUS) for _, labels in matched.values()))
    return dict(histories=8, five_menu_groups=len(matched), decision_states_per_arm=3)


def main_boundary(groups, report, lane):
    """Fix each recalled artifact. Mask only current prices or only current volumes."""
    require(lane in ("main31", "main35") and len(groups) == 32)
    costs, volumes, bound = {}, {}, _audit(report)
    modes, widths = {False, True}, {1, 2, 8, 16}
    for g, history in zip(groups, report["histories"], strict=True):
        require(history["owner"] == g["owner"] and history["notes"]["facts"] is None)
        for r in g["sequence"]:
            arm = r["arm"]
            require(arm in ARMS)
            req, _ = heldout(g, history, r, MODELS[lane])
            require(bound[req.slot] == req.sha256)
            note = history["notes"][arm]
            _match(costs, (g["owner"], arm, r["width"]), r["changed"], modes,
                   _masked(req, note, "prices"))
            _match(volumes, (g["owner"], arm, r["changed"]), r["width"], widths,
                   _masked(req, note, "volume"))
    require(len(costs) == 512 and all(v == modes for _, v in costs.values()))
    require(len(volumes) == 256 and all(v == widths for _, v in volumes.values()))
    return dict(histories=32, price_pairs=len(costs), volume_quartets=len(volumes))
