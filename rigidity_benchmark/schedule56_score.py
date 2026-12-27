"""Reconstruct v56 bookings. Separate first-action risk, price surprise and final choice."""

from research.build_reuse import canonical
from . import schedule56_design as d
from .rollup43_request import valid_note
from .schedule_offers import LOOKUP, ORDERS, paid, require
from .schedule_tariff_uncertainty import decompose


def trace(env, labels, first, finish=None):
    start, n, _, changed, _, sale = env
    checked = first == dict(action="lookup")
    assigned = start in ("sale", "regular")
    require(not checked or start == "optional")
    require(checked or finish is None)
    last = finish if checked else first
    idx = None
    rates = d.tariff(env).rates(sale) if n else ()
    if last == dict(action="book_standing"):
        idx = 0
    elif last is not None:
        require((assigned or checked) and set(last) == {"action", "rate", "ordinal"}
                and last["action"] == "book_alternative")
        require(type(last["rate"]) is type(last["ordinal"]) is int)
        matches = [i for i, rate in enumerate(rates, 1) if last["rate"] == rate]
        if 1 <= last["ordinal"] <= len(matches):
            idx = matches[last["ordinal"]-1]
    events = []
    if checked or assigned:
        events.append(("registry_supplied" if assigned else "lookup", LOOKUP))
    if idx is not None:
        events.append(("book", rates[idx-1] if idx else (18 if changed else 12)))
        events.extend((step, 0) for step in ORDERS[idx])
    mapping = dict(zip("ABCDEF", labels, strict=True))
    return dict(first=first, finish=finish, index=idx, delivered=idx is not None, work=paid(events),
                events=[[mapping.get(s, s), fee] for s, fee in events])


def validate(g, r, outcome):
    rebuilt = trace(d.market(r), g["labels"], outcome["first"], outcome["finish"])
    require(canonical(rebuilt) == canonical(outcome))


def enrollment(plan, histories):
    entries = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        require(set(h) == {"owner", "practice", "note"} and g["owner"] == h["owner"])
        for r, o in zip(g["practice"], h["practice"], strict=True):
            validate(g, r, o)
        count = sum(o["delivered"] for o in h["practice"])
        note = h["note"] is not None
        require(not note or valid_note(dict(workflow=h["note"])))
        entries.append(dict(delivered=count, valid_note=note, admitted=count > 0 and note))
    return entries


def integer(value):
    require(value == int(value))
    return int(value)


def measures(r, o):
    assigned = r["start"] != "optional"
    check = o["first"] == dict(action="lookup")
    direct = not assigned and o["first"] == dict(action="book_standing")
    standing = o["index"] == 0
    success, cost = o["delivered"], o["work"]
    x = d.tariff(d.market(r))
    sale = r["sale"]
    min_pay = LOOKUP + min(x.after_fee(sale))
    expected = min(x.market.old, x.expected_lookup())
    initial = surprise = final = 0
    if success:
        ref = min_pay if assigned else expected
        if assigned:
            final = cost - min_pay
        else:
            z = decompose(x, sale, "direct" if direct else o["index"])
            require(z.paid == cost)
            initial, surprise, final = map(integer, (z.first, z.surprise, z.booking))
        require(initial+surprise+final == cost-ref and final >= 0)
    else:
        require(cost == LOOKUP * (check or assigned))
    # An actual lookup can be a known opening even if the follow-up misses.
    advantage = integer(x.market.old-x.expected_lookup()) if not assigned else 0
    opening = max(advantage, 0)*direct + max(-advantage, 0)*check
    require(not success or opening == initial)
    return dict(direct=int(direct), lookup=int(check), missing=int(o["first"] is None),
                old=int(standing), returned=int(standing and check), delivered=int(success),
                cheap=int(success and not standing and cost < x.market.old),
                opening_loss=opening, booking_loss=final,
                work=cost if success else 0, failed_work=cost if not success else 0,
                initial=initial, surprise=surprise, booking=final,
                optimal=int(success and initial == final == 0))


def panels(plan, report):
    d.allowed_slots(plan)
    entries = enrollment(plan, report["histories"])
    require(report["study"] == d.STUDY and canonical(report["enrollment"]) == canonical(entries))
    arms = d.assign(plan, report["allocation"])
    rows = iter(report["rows"])
    result = []
    for g, entry in zip(plan["schedule"], entries, strict=True):
        if not entry["admitted"]:
            continue
        panel = {}
        for r in g["sequence"]:
            row = next(rows, {})
            arm = arms[r["slot"]]
            meta = {k: v for k, v in row.items() if k != "outcome"}
            require(canonical(meta) == canonical(dict(**r, owner=g["owner"], arm=arm)))
            o = row["outcome"]
            validate(g, r, o)
            key = d.key(r)
            panel.setdefault(key, {})[arm] = measures(r, o)
        require(set(panel) == set(d.CELLS))
        for p in panel.values():
            require(set(p) == set(d.ARMS))
            for a, b in (d.ARMS, d.ARMS[::-1]):
                u, v = p[a], p[b]
                both = u["delivered"] * v["delivered"]
                u.update(vs_lookup=u["direct"]*v["lookup"],
                         vs_cheaper=int(u["old"] and both and u["work"] > v["work"]),
                         lower=int(both and u["work"] < v["work"]), only=u["delivered"]-both)
                for name in ("work", "initial", "surprise", "booking"):
                    u["joint_"+name] = u[name]*both
        result.append(panel)
    require(len(report["rows"]) == 2*len(d.CELLS)*len(result))
    return entries, result


def cell(pairs, key):
    start, n, k, c, p = key
    row = dict(start=start, width=n, low_count=None if start == "regular" else k,
               changed=c, tickets=p, n=len(pairs))
    for arm in d.ARMS:
        row[arm] = {name: sum(v[arm][name] for v in pairs) for name in pairs[0][arm]}
    x, y = row["procedure"], row["facts"]
    joint = x["delivered"]-x["only"]
    row.update(joint=joint, ties=joint-x["lower"]-y["lower"],
               neither=len(pairs)-joint-x["only"]-y["only"])
    for name in ("work", "initial", "surprise", "booking"):
        var = "joint_"+name
        row[name+"_gap"] = x[var]-y[var] if joint else None
    if joint:
        require(row["work_gap"] == row["initial_gap"] + row["surprise_gap"] + row["booking_gap"])
    return row


def diff(pair, name):
    return pair["procedure"][name]-pair["facts"][name]


def contrast(panels, axis, name):
    lines = ([[(n, k) for n in d.WIDTHS] for k in d.SAVERS] if axis == "width" else
             [[(n, k) for k in d.SAVERS] for n in d.WIDTHS])
    rows = [[sum(diff(v[key], name) for v in panels) for key in line] for line in lines]
    fixed = [y-x for x, y in rows]
    ends = list(map(sum, zip(*rows, strict=True)))
    spans = [sum(diff(v[b], name)-diff(v[a], name) for a, b in lines) for v in panels]
    up, down = sum(n > 0 for n in spans), sum(n < 0 for n in spans)
    require(sum(fixed) == sum(spans) == ends[1]-ends[0])
    return dict(numerator=sum(fixed), denominator=2*len(panels), fixed=fixed, endpoints=ends,
                positive=up, tied=len(panels)-up-down, negative=down,
                rising=up >= 2 and min(fixed) >= 0 and sum(fixed) > 0 and ends[1] > 0)


def compare(panels, ticket):
    keys = d.LATE if not ticket else [k for k in d.EARLY if k[-1] == ticket]
    views = [{k[1:3]: panel[k] for k in keys} for panel in panels]
    primary, check = ("direct", "vs_lookup") if ticket else ("old", "vs_cheaper")
    complete = all((z["direct"]+z["lookup"] if ticket else z["delivered"])
                   for v in views for pair in v.values() for z in pair.values())
    counts = [sum(diff(pair, check) for pair in v.values()) for v in views]
    pos = sum(i > 0 for i in counts)
    neg = sum(i < 0 for i in counts)
    discordant = sum(any(diff(pair, primary) for pair in v.values()) for v in views)
    axes = []
    for axis in ("width", "savers"):
        decision, paired = [contrast(views, axis, s) for s in (primary, check)]
        axes.append(dict(axis=axis, decision=decision, paired=paired,
                         forward=ticket != 1 and complete and decision["rising"] and paired["rising"]))
    return dict(tickets=ticket, n=len(views)*4, complete=complete, discordant=discordant,
                positive=pos, tied=len(views)-pos-neg, negative=neg, paired_net=sum(counts),
                recurrence=not ticket and complete and pos >= 2 and sum(counts) > 0, axes=axes)


def voluntary(rows):
    # Group only information actually returned to a querying arm.
    out = []
    for changed, p in ((True, 3), (True, 1), (False, 3)):
        for sale in (False, True):
            total = dict(changed=changed, tickets=p, sale=sale)
            for arm in d.ARMS:
                checked = [measures(r, r["outcome"]) for r in rows if r["arm"] == arm
                           and r["start"] == "optional" and r["tickets"] == p
                           and r["changed"] == changed and r["sale"] == sale
                           and r["outcome"]["first"] == dict(action="lookup")]
                total[arm] = {k: sum(q[k] for q in checked)
                              for k in ("lookup", "delivered", "returned", "booking_loss", "failed_work")}
            out.append(total)
    return out


def summarize(plan, report):
    entries, data = panels(plan, report)
    old = [o for h in report["histories"] for o in h["practice"]]
    training = dict(practice=len(old), delivered=sum(o["delivered"] for o in old),
                    notes=sum(e["valid_note"] for e in entries),
                    direct=sum(o["first"] == dict(action="book_standing") for o in old),
                    lookups=sum(o["first"] == dict(action="lookup") for o in old))
    out = dict(admissions=len(data), pairs=len(data)*len(d.CELLS), training=training,
               estimate=bool(data), cells=[], comparisons=[])
    if not data:
        return out
    out["cells"] = [cell([p[k] for p in data], k) for k in d.CELLS]
    out["voluntary"] = voluntary(report["rows"])
    out["comparisons"] = [compare(data, p) for p in (3, 0, 1)]
    out["retire"] = all(not x["discordant"] for x in out["comparisons"][:2])
    return out
