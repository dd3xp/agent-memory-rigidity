"""Verify every acquisition and reconstruct held-out choices from the displayed ledger."""
from research.build_reuse import canonical
from .price44_request import valid_note
from .price44_score import verify
from .price46_design import ARMS, STUDY, allowed_slots, blocks, cheap, counterpart, prior, task
from .rollup43_score import exact


def admissions(plan, pool, histories):
    enrolled = []
    pairs = iter(histories)
    for g in plan["schedule"]:
        owner = g["owner"]
        b = pool[owner-1]
        authors = {}
        for w in g["writers"]:
            arm = w["arm"]
            h = next(pairs, {})
            if h.get("owner") != owner or h.get("arm") != arm or len(h["old"]) != 2:
                raise ValueError("Wrong history or ownership")
            wins = 0
            for i, action in enumerate(h["old"]):
                result = verify(action, task(b, g, writer=arm, old=i))
                if result["delivered"] != (result["plan"] == prior(b, g, arm)):
                    raise ValueError("Old solution differs")
                wins += result["delivered"]
            if h["note"] is not None and not valid_note(dict(workflow=h["note"])):
                raise ValueError("Invalid stored text")
            authors[arm] = dict(wins=wins, valid_note=h["note"] is not None)
        admitted = all(a["wins"] and a["valid_note"] for a in authors.values())
        enrolled.append(dict(owner=owner, authors=authors, admitted=admitted))
    if next(pairs, None) is not None or len(histories) != 12:
        raise ValueError("Unexpected author count")
    return enrolled


def rounds(plan, enrolled):
    active = {e["owner"] for e in enrolled if e["admitted"]}
    for first in range(0, 24, 3):
        yield [(g, g["sequence"][first:first+3]) for g in plan["schedule"] if g["owner"] in active]


def summarize(plan, report):
    allowed_slots(plan)
    pool = blocks()
    enrolled = admissions(plan, pool, report["histories"])
    if report["study"] != STUDY or canonical(report["enrollment"]) != canonical(enrolled):
        raise ValueError("Wrong study or enrollment")
    rows = iter(report["rows"])
    comparisons, signs = [], []
    for turn in rounds(plan, enrolled):
        for g, triple in turn:
            owner, x = g["owner"], triple[0]
            b = pool[owner-1]
            anchors = {k: prior(b, g, k) for k in ("a", "b")}
            tariff_low = cheap(g, x["changed"])
            tariff_high = counterpart(tariff_low)
            spec = task(b, g, item=x)
            results = {}
            for item in triple:
                row = next(rows, {})
                if {k: v for k, v in row.items() if k != "outcome"} != dict(**item, owner=owner):
                    raise ValueError("Misplaced or missing observation")
                verified = verify(row["outcome"], spec)
                product = next((a for a, p in anchors.items() if verified["plan"] == p), "other")
                results[item["arm"]] = dict(**verified, product=product)
            if set(results) != set(ARMS):
                raise ValueError("Missing arm")
            sign = None
            if x["width"] > 1:
                sign = int(results[tariff_high]["product"] == tariff_high) - int(
                    results[tariff_low]["product"] == tariff_high)
                signs.append(sign)
            comparisons.append(dict(owner=owner, scene=x["scene"], width=x["width"], changed=x["changed"],
                                    cheap_before=g["cheap_before"], cheap=tariff_low, costly=tariff_high,
                                    primary=sign, outcomes=results))
    if len(report["rows"]) != 3*len(comparisons):
        raise ValueError("Unused observation")
    return dict(registered=exact(signs), comparisons=comparisons)
