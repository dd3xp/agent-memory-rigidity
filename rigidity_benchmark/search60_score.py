"""Score actual paths. Keep the cost of opening separate from choice after opening."""

from collections import Counter

from research.build_reuse import canonical
from . import search60_design as d
from .rollup43_request import valid_note
from .schedule_offers import require


def trace(g, r, first, finish=None):
    (old, price), others = d.options(g, r)
    opened = first == {"action": "lookup"}
    listed = r["mode"] == "listed"
    require(not opened or r["mode"] == "gate")
    require(opened or finish is None)
    choice = finish if opened else first
    selection = None
    events = []
    if opened:
        events.append(["lookup", r["fee"]])
    if choice == {"action": "book_standing"}:
        selection = old
    elif choice is not None:
        require((opened or listed) and set(choice) == {"action", "rate", "ordinal"}
                and choice["action"] == "book_alternative"
                and type(choice["ordinal"]) is type(choice["rate"]) is int)
        band = [bits for bits, rate in others if rate == choice["rate"]]
        if 1 <= choice["ordinal"] <= len(band):
            selection = band[choice["ordinal"]-1]
            if listed:
                events.append(["switch", r["fee"]])
    if selection:
        task = d.ledger(g, r)
        events.append(["standing" if selection == old else "alternative", 0])
        for line, bit in zip(sorted(task["streams"], key=lambda l: l["stream"]), selection, strict=True):
            method = d.ORDERS[int(bit)]
            events.append([line["stream"]+"."+method, line["prices"][method]])
        require(sum(v for _, v in events[-7:]) == dict([(old, price), *others])[selection])
    else:
        events.append(["no_booking", 0])
    return dict(first=first, finish=finish, delivered=bool(selection), selected=selection,
                events=events, work=sum(v for _, v in events))


def validate(g, r, outcome):
    require(canonical(trace(g, r, outcome["first"], outcome["finish"])) == canonical(outcome))


def enrollment(plan, histories):
    result = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        require(set(h) == {"owner", "practice", "note"} and g["owner"] == h["owner"])
        for r, o in zip(g["practice"], h["practice"], strict=True):
            validate(g, r, o)
        count = sum(o["delivered"] for o in h["practice"])
        note = h["note"] is not None
        require(not note or valid_note(dict(workflow=h["note"])))
        result.append(dict(delivered=count, valid_note=note, admitted=note and any(
            o["selected"] == d.order_bits(g) for o in h["practice"])))
    return result


def measures(g, r, o):
    validate(g, r, o)
    require("scene" in r)
    (old, price), others = d.options(g, r)
    gate = r["mode"] == "gate"
    opened = o["first"] == {"action": "lookup"}
    direct = o["first"] == {"action": "book_standing"}
    prior = o["selected"] == old
    success, paid = o["delivered"], o["work"]
    alternative = min(v for _, v in others)
    # The gate charges even on falling back. A visible registry only charges for a switch.
    visit = r["fee"] + min(price, alternative)
    optimum = min(price, r["fee"]+alternative)
    opening = (int(direct)*(price-optimum) + int(opened)*(visit-optimum)) if gate else 0
    final = paid - optimum - opening if success else 0
    require(final >= 0 and (success or paid == r["fee"]*int(opened)))
    return dict(standing=int(prior), direct=int(direct), lookup=int(opened),
                old_after_lookup=int(prior and opened), invalid_open=int(o["first"] is None),
                delivery=int(success), cheaper=int(success and paid < price),
                optimum=int(success and paid == optimum), opening_loss=opening,
                final_loss=final, completed_cost=paid*int(success), failed_cost=paid*int(not success))


def paired(plan, report):
    d.allowed_slots(plan)
    entries = enrollment(plan, report["histories"])
    require(report["study"] == d.STUDY and canonical(entries) == canonical(report["enrollment"]))
    arms = d.assign(plan, report["allocation"])
    stream = iter(report["rows"])
    for g, e in zip(plan["schedule"], entries, strict=True):
        if not e["admitted"]:
            continue
        cells = {}
        for r in g["sequence"]:
            row = next(stream, None)
            arm = arms[r["slot"]]
            require(row is not None and canonical(row) == canonical(dict(
                **r, owner=g["owner"], arm=arm, outcome=row["outcome"])))
            cells.setdefault(d.cell(r), {})[arm] = measures(g, r, row["outcome"])
        require(len(cells) == len(d.CELLS) and all(set(v) == set(d.ARMS) for v in cells.values()))
        yield cells
    require(next(stream, None) is None)


def contrast(f, p, mode):
    gate = mode.startswith("gate")
    def forward(a, b):
        return int(a["direct"] and (b["lookup"] if gate else b["delivery"] and not b["standing"]))

    joint = f["delivery"] and p["delivery"]
    def loss(a, b):
        return int(a["direct"] and b["cheaper"])

    diff = p["completed_cost"] - f["completed_cost"] if joint else 0
    early = p["opening_loss"] - f["opening_loss"] if joint else 0
    late = p["final_loss"] - f["final_loss"] if joint else 0
    require(diff == early + late)
    return dict(plus=forward(p, f), reverse=forward(f, p), net=forward(p, f)-forward(f, p),
                costly=loss(p, f), costly_reverse=loss(f, p), harm=loss(p, f)-loss(f, p),
                joint=joint, joint_gap=diff, opening_gap=early, final_gap=late,
                facts_only=f["delivery"]-joint, procedure_only=p["delivery"]-joint,
                neither=int(not (p["delivery"] or f["delivery"])))


def histogram(values):
    return dict(positive=sum(v > 0 for v in values), zero=values.count(0),
                negative=sum(v < 0 for v in values), net=sum(values))


def summarize(plan, report):
    per = list(paired(plan, report))
    out = dict(retained=len(per), candidates=len(plan["schedule"]), pairs=len(per)*len(d.CELLS),
               cells={}, contrasts={})
    if not per:
        return out
    by_cell = {}
    for key in sorted(per[0]):
        groups = [c[key] for c in per]
        entries = [contrast(row["facts"], row["procedure"], key) for row in groups]
        by_cell[key] = entries
        out["cells"][key] = {arm: dict(sum((Counter(row[arm]) for row in groups), Counter()))
                             for arm in d.ARMS}
        for arm in d.ARMS:
            for k in groups[0][arm]:
                out["cells"][key][arm].setdefault(k, 0)
        out["cells"][key]["pairs"] = {k: sum(v[k] for v in entries) for k in entries[0]}
    for key in ("net", "harm"):
        def increases(mode):
            return [h[key]-l[key] for h, l in
                    zip(by_cell[mode+"-changed-10"], by_cell[mode+"-changed-2"], strict=True)]
        gate, listed = increases("gate"), increases("listed")
        extra = [g-l for g, l in zip(gate, listed, strict=True)]
        out["contrasts"][key] = dict(gate=histogram(gate), listed=histogram(listed),
                                     gap=histogram(extra))
    return out
