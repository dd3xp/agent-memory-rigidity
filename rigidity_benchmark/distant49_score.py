"""Audit every native order, then compare widths within independent acquisitions."""
from math import comb

from research.build_reuse import canonical
from .distant49_design import (CONDITIONS, STUDY, WEIGHTS, WIDTHS, allowed_slots,
                               assign, job, jobs)
from .distant_request import ORDERS, valid_note


def encode(plan):
    return "".join("1" if n in plan else "0" for n in jobs.NAMES)


def anchor(group):
    return encode({group["names"][jobs.NAMES.index(c)] for c in jobs.geometry.OLD})


def verify(action, spec, old):
    """Use direct arithmetic, independent of the event materializer and returned totals."""
    bits, status = action["plan"], action["status"]
    if bits is None:
        if status not in ("invalid", "blocked", "output_limit"):
            raise ValueError("Missing terminal response")
        totals, accepted, charges = None, False, {}
    else:
        if (status != "submitted" or type(bits) is not str or len(bits) != len(jobs.NAMES)
                or set(bits) - set("01")):
            raise ValueError("Unexpected decision")
        rows = sorted(spec["streams"], key=lambda r: r["stream"])
        totals = {k: sum(r[k]*int(b) for r, b in zip(rows, bits, strict=True)) for k in ("amount", "volume")}
        accepted = (totals["amount"] == spec["target"]
                    and abs(totals["volume"]-spec["center"]) <= spec["tolerance"])
        charges = {r["stream"]: r["prices"][ORDERS[int(b)]] for r, b in zip(rows, bits, strict=True)}
    paid = sum(charges.values())
    expected = dict(plan=bits, status=status, delivered=accepted, totals=totals, charges=charges,
                    operations=len(jobs.NAMES) if bits else 0, cost=paid)
    possibilities = {encode(plan): price for plan, price in jobs.options(spec).items()}
    if (canonical(action) != canonical(expected) or old not in possibilities
            or accepted != (bits in possibilities) or (accepted and possibilities[bits] != paid)):
        raise ValueError("Order, cost or eligibility mismatch")
    best = min(possibilities.values())
    return dict(old=bits == old, optimal=accepted and paid == best, price=paid,
                delivered=accepted, absent=bits is None, regret=paid-best if accepted else None,
                edits=sum(x != y for x, y in zip(bits, old, strict=True)) if bits else None)


def admissions(plan, histories):
    entries = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        if g["owner"] != h["owner"] or len(h["old"]) != 2:
            raise ValueError("Missing history or owner mismatch")
        wins = sum(verify(a, j, anchor(g))["delivered"] for a, j in zip(h["old"], g["old"], strict=True))
        if h["note"] is not None and not valid_note(dict(workflow=h["note"])):
            raise ValueError("Invalid stored text")
        entries.append(dict(owner=g["owner"], wins=wins, valid=h["note"] is not None,
                            admitted=bool(wins and h["note"])))
    return entries


def rounds(plan, enrolled):
    selected = {e["owner"] for e in enrolled if e["admitted"]}
    for i in range(0, 2*len(CONDITIONS), 2):
        yield [(g, g["sequence"][i:i+2]) for g in plan["schedule"] if g["owner"] in selected]


def trend(values):
    return sum(a*b for a, b in zip(WEIGHTS, values, strict=True))


def sign_test(scores):
    if not scores:
        return None
    n = len(scores)
    pos, neg = sum(s > 0 for s in scores), sum(s < 0 for s in scores)
    support = 2**(pos+neg)
    extreme = min(support, 2*sum(comb(pos+neg, k) for k in range(min(pos, neg)+1)))
    total = sum(scores)
    return dict(histories=n, positive=pos, negative=neg, tied=n-pos-neg, sum=total, mean_slope=total/(10*n),
                numerator=extreme, denominator=support, p=extreme/support,
                upward=total > 0 and pos > neg and 20*extreme <= support,
                downward=total < 0 and neg > pos and 20*extreme <= support)


def summarize(plan, report):
    allowed_slots(plan)
    entries = admissions(plan, report["histories"])
    arms = assign(plan, report["allocation"])
    if report["study"] != STUDY or canonical(entries) != canonical(report["enrollment"]):
        raise ValueError("Unexpected enrollment")
    stream = iter(report["rows"])
    comparisons = {e["owner"]: {} for e in entries if e["admitted"]}
    for turn in rounds(plan, entries):
        for g, pair in turn:
            spec, old = job(g, pair[0]), anchor(g)
            outcomes = {}
            for x in pair:
                row = next(stream, {})
                arm = arms[x["slot"]]
                expected = dict(**x, owner=g["owner"], arm=arm)
                if canonical({k: v for k, v in row.items() if k != "outcome"}) != canonical(expected):
                    raise ValueError("Unmatched decision")
                outcomes[arm] = verify(row["outcome"], spec, old)
            a, f = outcomes["procedure"], outcomes["facts"]
            delta, both = int(a["old"])-int(f["old"]), a["delivered"] and f["delivered"]
            cell = (pair[0]["width"], pair[0]["changed"])
            comparisons[g["owner"]][cell] = dict(**outcomes, delta=delta, joint=both,
                cost=a["price"]-f["price"] if both else None,
                old_cost=(12*delta if cell[1] else 0) if both else None)
    if next(stream, None) is not None or any(set(c) != set(CONDITIONS) for c in comparisons.values()):
        raise ValueError("Unexpected decision coverage")
    scores = [trend(c[w, True]["delta"] for w in WIDTHS) for c in comparisons.values()]
    # Keep only serializable numerical records in the private offline reconstruction.
    return dict(registered=sign_test(scores), pairs=[
        dict(owner=owner, width=w, changed=flag, **cells[w, flag])
        for owner, cells in comparisons.items() for w, flag in CONDITIONS])
