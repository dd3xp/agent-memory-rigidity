"""Restricted projection of a sealed ledger experiment. Only finite actions leave the private tree."""
from research.build_reuse import canonical
from .incumbent_public import check_ledger
from .rollup43_design import ATTEMPT_CAP, STUDY, allowed_slots, blocks, ledger
from .rollup43_request import execute_plan, valid_note
from .rollup43_score import summarize


def finite(slot, record):
    return dict(slot=slot, plan=record["plan"], status=record["status"])


def project(plan, report, audit):
    """Strip workflow strings and provider identifiers before reconstructing the public report."""
    allowed = allowed_slots(plan)
    learning = []
    for g, h in zip(plan["schedule"], report["histories"], strict=True):
        note = h["note"]
        if note is not None and not valid_note({"workflow": note}):
            raise ValueError("Out-of-bounds note")
        old = [finite(s, r) for s, r in zip(g["acquisition"][:2], h["old"], strict=True)]
        learning.append(dict(owner=h["owner"], valid_note=bool(note), old=old))
    public = dict(study=STUDY, learning=learning,
                  decisions=[finite(r["slot"], r["outcome"]) for r in report["rows"]])
    receipts = []
    for c in audit:
        if any(c[k] != value for k, value in allowed[c["slot"]].items()):
            raise ValueError("Unregistered decision")
        attempts = [{k: a[k] for k in ("status", "receipt_sha256", "usage")}
                    for a in c["physical_attempts"]]
        receipts.append(dict(slot=c["slot"], model=c["model"], reported_effort=c["reported_effort"],
                             status=c["status"], physical_attempts=attempts))
    rebuilt = restore(plan, public, receipts)
    if (canonical(report["rows"]) != canonical(rebuilt["rows"])
            or canonical(report["enrollment"]) != canonical(rebuilt["enrollment"])
            or [h["old"] for h in report["histories"]] != [h["old"] for h in rebuilt["histories"]]
            or summarize(plan, report) != summarize(plan, rebuilt)):
        raise ValueError("Finite replay disagrees with the native report")
    return public, receipts


def restore(plan, public, receipts):
    allowed, pool = allowed_slots(plan), blocks()
    if set(public) != {"study", "learning", "decisions"} or public["study"] != STUDY:
        raise ValueError("Unexpected source")
    ordered = [s for g in plan["schedule"] for s in g["acquisition"]]
    rows, enrollment, histories, terminals = [], [], [], {}
    stream = iter(public["decisions"])

    def rebuild(slot, spec, action):
        if not action or set(action) != {"slot", "status", "plan"} or action["slot"] != slot:
            raise ValueError("Missing or crossed action")
        state = execute_plan(spec, action["plan"], action["status"])
        terminals[slot] = {"submitted": "execute", "blocked": "refusal"}.get(state["status"], state["status"])
        return state

    for g, h in zip(plan["schedule"], public["learning"], strict=True):
        owner, valid = g["owner"], h["valid_note"]
        if (set(h) != {"owner", "valid_note", "old"} or type(valid) is not bool
                or type(h["owner"]) is not int or owner != h["owner"] or len(h["old"]) != 2):
            raise ValueError("Unregistered acquisition")
        block = pool[owner-1]
        old = [rebuild(g["acquisition"][i], ledger(block, g, old=i), a) for i, a in enumerate(h["old"])]
        wins = sum(x["delivered"] for x in old)
        admitted = bool(wins and valid)
        enrollment.append(dict(owner=owner, valid_note=valid, wins=wins, admitted=admitted))
        histories.append(dict(owner=owner, valid_note=valid, old=old))
        if admitted:
            for x in g["sequence"]:
                ordered.append(x["slot"])
                result = rebuild(x["slot"], ledger(block, g, item=x), next(stream, None))
                rows.append(dict(**x, owner=owner, outcome=result))

    if list(stream) or [c["slot"] for c in receipts] != ordered:
        raise ValueError("Extra action or missing receipt")
    trace = [dict(slot=s, outcome={"terminal": t}) for s, t in terminals.items()]
    slots = check_ledger(allowed, trace, receipts)
    if sum(len(c["physical_attempts"]) for c in receipts) > ATTEMPT_CAP:
        raise ValueError("Budget exceeded")
    for g, h in zip(plan["schedule"], histories, strict=True):
        if h["valid_note"] and slots[g["acquisition"][2]]["status"] != "completed":
            raise ValueError("Missing successful writer call")
    replay = dict(study=STUDY, histories=histories, enrollment=enrollment, rows=rows)
    summarize(plan, replay)
    return replay
