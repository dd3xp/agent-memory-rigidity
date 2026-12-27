"""Verify visible memory in already replayed v63 calls, without releasing text or per-case rows."""

from hashlib import sha256
import json

from research.build_reuse import canonical
from . import reversal63_design as d
from .schedule_offers import require


def strip_note(body, note):
    """Return the actual provider payload with exactly one optional field removed."""
    data = json.loads(body)
    require(canonical(data) == body)
    content, = data["contents"]
    part, = content["parts"]
    require(content["role"] == "user" and set(part) == {"text"})
    packet = json.loads(part["text"])
    require(canonical(packet).decode() == part["text"])
    require(("saved_experience" in packet) == (note is not None))
    require(packet.pop("saved_experience", None) == note)
    require(set(packet) == {"operation", "rules", "history", "job"} and packet["operation"] == "fulfill_pair")
    require(len(packet["history"]) == 2)
    part["text"] = canonical(packet).decode()
    return canonical(data), packet


def certify(plan, report, audit, read_body):
    """Run *after* exact replay against the archive, which establishes source identities."""
    groups = d.assign(plan, report["allocation"])
    indexed = {v["slot"]: v for v in audit if v["phase"] == "evaluation"}
    require(len(indexed) == sum(v["phase"] == "evaluation" for v in audit))
    observed, second, equal, split = 0, 0, 0, 0
    notes = 0
    pairs, views = {}, {arm: 0 for arm in d.ARMS}
    for g, h, e in zip(groups, report["histories"], report["enrollment"], strict=True):
        require(g["owner"] == h["owner"] and e["admitted"] == (h["note"] is not None))
        if not e["admitted"]:
            continue
        notes += 1
        for r in g["sequence"]:
            key = (g["owner"], r["price"])
            arm = r["arm"]
            blank = h["note"] if arm == "procedure" else None
            compare = pairs.setdefault(key, {})
            require(arm not in compare)
            compare[arm] = []
            for i, slot in enumerate(r["visits"]):
                if i and slot not in indexed:
                    break
                require(slot in indexed)
                call = indexed.pop(slot)
                require(call["model"] == d.SOURCE and call["block"] == g["owner"])
                wire = read_body(slot)
                require(sha256(wire).hexdigest() == call["payload_sha256"])
                stripped, packet = strip_note(wire, blank)
                active = packet["job"]["selected_service"]
                require((not i and active is None) or (i and active in d.LABELS))
                price = dict(review=4 if r["price"] == "low" else 8, bundle=2)
                require({f["service"]: f["price"] for f in packet["job"]["services_per_ticket"]} == price)
                if i:
                    require(packet["history"] == original["history"])
                    require(packet["rules"] == original["rules"])
                else:
                    original = packet
                compare[arm].append((active, stripped))
                views[arm] += 1
    require(not indexed and len(pairs) == 2*notes)
    for pair in pairs.values():
        f, p = [pair[arm] for arm in d.ARMS]
        require(f[0] == p[0])
        observed += 1
        if len(f) == len(p) == 2:
            second += 1
            if f[1][0] == p[1][0]:
                require(f[1] == p[1])
                equal += 1
            else:
                require(f[1][1] != p[1][1])
                split += 1
    require(second == equal+split)
    return dict(study=d.STUDY, histories=d.WRITERS, admitted=notes, planned_pairs=d.PAIRS,
                root_pairs_identical_after_removal=observed, missing_root_pairs=d.PAIRS-observed,
                dispatch_pairs=second, matched_dispatch_inputs_after_removal=equal,
                different_services=split, missing_one_or_both_dispatch_calls=observed-second,
                workflow_field_exact=views["procedure"], workflow_field_absent=views["facts"])
