"""Audit observed actions from raw line items and score the registered writer contrast."""
from collections import Counter
from math import comb

from research.build_reuse import canonical
from .openness47_design import A, STUDY, WIDTHS, allowed_slots, display, task
from .price44_design import optimize
from .price44_request import ORDERS, valid_note
from .rollup_geometry import PLANS


def verify(action, job):
    bits = action["plan"]
    rows = sorted(job["streams"], key=lambda x: x["stream"])
    if bits is None:
        if action["status"] not in ("blocked", "invalid", "output_limit"):
            raise ValueError("Nonterminal no-action")
        amounts, charges, delivered = None, {}, False
    else:
        if bits not in PLANS or action["status"] != "submitted":
            raise ValueError("Malformed action")
        amounts = {k: sum(r[k] * int(b) for r, b in zip(rows, bits, strict=True))
                   for k in ("amount", "volume")}
        charges = {r["stream"]: r["prices"][ORDERS[int(b)]] for r, b in zip(rows, bits, strict=True)}
        delivered = (amounts["amount"] == job["target"]
                     and abs(amounts["volume"] - job["center"]) <= job["tolerance"])
    paid = sum(charges.values())
    expected = dict(plan=bits, delivered=delivered, totals=amounts, charges=charges,
                    cost=paid, status=action["status"], operations=7 if bits else 0)
    if canonical(expected) != canonical(action):
        raise ValueError("Plan, operation or payment mismatch")
    best, optimum = optimize(job)
    if delivered and (paid < best or (paid == best) != (bits == optimum)):
        raise ValueError("Inconsistent optimum")
    return dict(delivered=delivered, price=paid, regret=paid-best if delivered else None,
                optimal=delivered and paid == best, absent=bits is None)


def admissions(plan, histories):
    result = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        if g["owner"] != h["owner"] or len(h["old"]) != 2:
            raise ValueError("History mismatch")
        wins = sum(verify(action, task(g, old=i))["delivered"] for i, action in enumerate(h["old"]))
        if h["note"] is not None and not valid_note(dict(workflow=h["note"])):
            raise ValueError("Unexpected workflow")
        result.append(dict(owner=h["owner"], wins=wins, admitted=bool(wins and h["note"])))
    return result


def rounds(plan, enrolled):
    active = {e["owner"] for e in enrolled if e["admitted"]}
    for i in range(0, 16, 2):
        yield [(g, g["sequence"][i:i+2]) for g in plan["schedule"] if g["owner"] in active]


def sign_check(gains):
    n = len(gains)
    counts = Counter(gains)
    if set(counts) - set(range(-2, 3)):
        raise ValueError("Invalid interaction")
    pos, neg = counts[1]+counts[2], counts[-1]+counts[-2]
    support = 2 ** (pos + neg)
    extreme = min(support, 2*sum(comb(pos+neg, j) for j in range(min(pos, neg)+1)))
    total = sum(gains)
    return dict(histories=n, counts=[counts[i] for i in range(-2, 3)],
                positive=pos, negative=neg, tied=counts[0], mean=total/n if n else None,
                sign_share=pos/(pos+neg) if pos+neg else None,
                extreme=extreme, support=support, p=extreme/support if n else None,
                positive_support=bool(total > 0 and pos > neg and 20*extreme <= support),
                reverse_support=bool(total < 0 and neg > pos and 20*extreme <= support))


def summarize(plan, report):
    allowed_slots(plan)
    enrolled = admissions(plan, report["histories"])
    if report["study"] != STUDY or canonical(enrolled) != canonical(report["enrollment"]):
        raise ValueError("Enrollment mismatch")
    rows = iter(report["rows"])
    pairs, observations = [], {}
    for turn in rounds(plan, enrolled):
        for g, items in turn:
            key = display(A, g["names"])
            results = {}
            for x in items:
                row = next(rows, {})
                if {k: v for k, v in row.items() if k != "outcome"} != dict(**x, owner=g["owner"]):
                    raise ValueError("Incomplete or misplaced evaluation")
                result = verify(row["outcome"], task(g, item=x))
                results[x["arm"]] = dict(**result, old=row["outcome"]["plan"] == key)
            a, f = results["procedure"], results["facts"]
            both = a["delivered"] and f["delivered"]
            width, changed = x["width"], x["changed"]
            d = int(a["old"]) - int(f["old"])
            observations[g["owner"], width, changed] = d
            pairs.append(dict(width=width, changed=changed, outcomes=results, delta=d, joint=both,
                              cost=a["price"]-f["price"] if both else None,
                              old_cost=12*d if both and changed and width > 1 else 0 if both else None))
    if next(rows, None) is not None:
        raise ValueError("Extra decision")
    changes = [observations[e["owner"], 16, True] - observations[e["owner"], 2, True]
               for e in enrolled if e["admitted"]]
    cells = []
    for k in WIDTHS:
        for flag in (False, True):
            subset = [p for p in pairs if p["width"] == k and p["changed"] == flag]
            totals = {arm: {field: sum(p["outcomes"][arm][field] for p in subset)
                            for field in ("old", "delivered", "optimal", "absent", "price")}
                      for arm in ("procedure", "facts")}
            cells.append(dict(width=k, changed=flag, n=len(subset), totals=totals,
                              joint=sum(p["joint"] for p in subset), net=sum(p["delta"] for p in subset),
                              cost=sum(p["cost"] for p in subset if p["joint"]),
                              old_cost=sum(p["old_cost"] for p in subset if p["joint"])))
    return dict(registered=sign_check(changes), cells=cells, comparisons=pairs)
