"""Reconstruct sums with the raw columns, then score paired choices."""
from math import comb
from .rollup_geometry import PLANS
from .rollup43_design import STUDY, anchor, blocks, check_plan, internal, ledger


def outcome(row, spec):
    p = row["plan"]
    if p is None:
        if (row["status"] not in ("invalid", "blocked", "output_limit") or row["totals"] is not None
                or row["operations"] != 0 or row["delivered"] is not False):
            raise ValueError("Unverified absence")
        return False
    if p not in PLANS or row["status"] != "submitted" or row["operations"] != 7:
        raise ValueError("Unknown plan or accounting")
    picked = [e for e in spec["streams"] if p[ord(e["stream"])-ord("A")] == "1"]
    totals = {k: sum(r[k] for r in picked) for k in ("amount", "volume")}
    ok = (totals["amount"] == spec["target"] and abs(totals["volume"]-14) <= spec["tolerance"])
    if row["totals"] != totals or row["delivered"] is not ok:
        raise ValueError("Published state disagrees with direct sums")
    return ok


def exact(signed):
    if not signed:
        return None
    pos, neg = signed.count(1), signed.count(-1)
    n = pos+neg
    if signed.count(0) + n != len(signed):
        raise ValueError("Expected signed outcomes")
    support = 2**n
    extreme = sum(comb(n, i) for i in range(n+1) if abs(2*i-n) >= abs(pos-neg))
    return dict(scenes=len(signed), positive=pos, negative=neg, zero=len(signed)-n, net=pos-neg,
                rate=(pos-neg)/len(signed), support=support, extreme=extreme, two_sided_p=extreme/support)


def summarize(plan, report):
    check_plan(plan)
    if report["study"] != STUDY:
        raise ValueError("Unregistered study")
    rows = iter(report["rows"])
    pairs, signed = [], []
    pool = blocks()
    for group, h, e in zip(plan["schedule"], report["histories"], report["enrollment"], strict=True):
        owner = group["owner"]
        block = pool[owner-1]
        if h["owner"] != owner or len(h["old"]) != 2:
            raise ValueError("Unexpected learning source")
        wins = sum(outcome(r, ledger(block, group, old=i)) for i, r in enumerate(h["old"]))
        valid = h["valid_note"] if "valid_note" in h else bool(h["note"])
        admitted = bool(wins and valid)
        if e != dict(owner=owner, wins=wins, valid_note=valid, admitted=admitted):
            raise ValueError("Admission gate mismatch")
        if not admitted:
            continue
        pending = {}
        for x in group["sequence"]:
            row = next(rows, {})
            if {k: v for k, v in row.items() if k != "outcome"} != dict(**x, owner=owner):
                raise ValueError("Missing or crossed assignment")
            obj = row["outcome"]
            delivered = outcome(obj, ledger(block, group, item=x))
            old, correct = anchor(group), anchor(group, x["changed"])
            p = obj["plan"]
            goal = ledger(block, group, item=x)["target"]
            oracle, = (cell for cell in block["cells"] if cell["ledger"] == x["ledger"]
                       and cell["amount"] == goal and cell["tolerance"] == x["width"])
            if delivered != (p is not None and internal(p, group["names"]) in oracle["solutions"]):
                raise ValueError("Enumerated solutions disagree")
            if p is None:
                label = "absent"
            elif p == old:
                label = "obsolete" if x["changed"] else "retained_valid"
            elif p == correct:
                label = "nearest_repair"
            else:
                label = "other_valid" if delivered else "other_wrong"
            pending[x["arm"]] = dict(slot=x["slot"], plan=p, delivered=delivered, label=label)
            if x["position"] == 2:
                note, off = pending["note"], pending["off"]
                term = int(note["plan"] == old)-int(off["plan"] == old)
                if x["changed"]:
                    signed.append(term)
                pairs.append(dict(owner=owner, scene=x["scene"], ledger=x["ledger"], changed=x["changed"],
                                  width=x["width"], previous=old, closest=correct, **pending,
                                  delta=int(note["delivered"])-int(off["delivered"]),
                                  primary=term if x["changed"] else None))
                pending = {}
    if next(rows, None) is not None or 2*len(pairs) != len(report["rows"]):
        raise ValueError("Unexpected rows")
    return dict(registered=exact(signed), pairs=pairs)
