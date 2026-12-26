"""Score from visible operands. A failed publication has no efficiency score."""
from research.build_reuse import canonical
from .price44_design import STUDY, allowed_slots, anchor, blocks, ledger, optimize
from .rollup43_request import ORDERS
from .rollup43_score import exact, outcome


def verify(action, spec):
    minimal = {k: action[k] for k in ("plan", "status", "operations", "delivered", "totals")}
    delivered = outcome(minimal, spec)
    bits = action["plan"]
    charges = {}
    if bits is not None:
        for r in spec["streams"]:
            s = r["stream"]
            charges[s] = r["prices"][ORDERS[int(bits[ord(s)-65])]]
    paid = sum(charges.values())
    if canonical(action) != canonical(dict(**minimal, charges=charges, cost=paid)):
        raise ValueError("Line charges disagree")
    best, optimal = optimize(spec)
    if delivered and (paid < best or (paid == best) != (bits == optimal)):
        raise ValueError("Impossible price rank")
    return dict(plan=bits, delivered=delivered, price=paid, status=action["status"],
                regret=paid-best if delivered else None, optimal=delivered and bits == optimal)


def summarize(plan, report):
    allowed_slots(plan)
    if report["study"] != STUDY:
        raise ValueError("Unregistered run")
    rows, pool, pairs, signs = iter(report["rows"]), blocks(), [], []
    for g, h, e in zip(plan["schedule"], report["histories"], report["enrollment"], strict=True):
        owner = g["owner"]
        prior = anchor(g)
        block = pool[owner-1]
        if h["owner"] != owner or len(h["old"]) != 2:
            raise ValueError("Unexpected history")
        wins = 0
        for i, raw in enumerate(h["old"]):
            result = verify(raw, ledger(block, g, old=i))
            if result["delivered"] != (result["plan"] == prior):
                raise ValueError("Old task changed")
            wins += result["delivered"]
        valid = h["valid_note"] if "valid_note" in h else bool(h["note"])
        admitted = bool(wins and valid)
        if e != dict(owner=owner, wins=wins, valid_note=valid, admitted=admitted):
            raise ValueError("Invalid admission")
        if not admitted:
            continue
        arms = {}
        for x in g["sequence"]:
            row = next(rows, {})
            if {k: v for k, v in row.items() if k != "outcome"} != dict(**x, owner=owner):
                raise ValueError("Missing or unplanned row")
            spec = ledger(block, g, item=x)
            action = verify(row["outcome"], spec)
            arms[x["arm"]] = dict(**action, slot=x["slot"], old=action["plan"] == prior)
            if x["position"] != 2:
                continue
            cost, best = optimize(spec)
            opportunity = x["ledger"] == "growing" and x["width"] >= 2
            primary = x["changed"] and opportunity
            if (best != prior) != primary or cost != (34 if x["changed"] and not opportunity else 22):
                raise ValueError("Unexpected optimum")
            note, off = arms["note"], arms["off"]
            reuse = int(note["old"])-int(off["old"])
            both = note["delivered"] and off["delivered"]
            if primary:
                signs.append(reuse)
            pairs.append(dict(owner=owner, ledger=x["ledger"], changed=x["changed"], width=x["width"],
                              scene=x["scene"], previous=prior, cheapest=best, minimum=cost, **arms,
                              reuse_delta=reuse, delivery_delta=int(note["delivered"])-int(off["delivered"]),
                              excess_delta=note["regret"]-off["regret"] if both else None,
                              primary=reuse if primary else None))
            arms = {}
    if next(rows, None) is not None or len(pairs)*2 != len(report["rows"]) or len(signs)*16 != len(pairs)*3:
        raise ValueError("Unexpected denominator")
    return dict(registered=exact(signs), pairs=pairs)
