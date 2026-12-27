"""Rebuild the physical transitions, separate dispatch regret from failed corrections."""

from research.build_reuse import canonical
from . import relay57_design as d
from .rollup43_request import valid_note
from .schedule_offers import require


def chosen(r, first):
    if type(first) is dict and first.get("action") == "dispatch" and set(first) == {"action", "relay"}:
        if isinstance(first["relay"], str) and first["relay"] in r["routes"]:
            return first["relay"]
    return None


def trace(r, first, finish=None):
    relay = chosen(r, first)
    current = r["initial"]
    events = []
    repair = None
    if relay is None:
        require(finish is None)
    else:
        current = d.flip(current, r["routes"][relay])
        events.append(["dispatch", relay, current, 2])
        if finish and finish.get("action") == "correct" and set(finish) == {"action", "boxes"}:
            value = finish["boxes"]
            if type(value) is str and set(value) <= set(d.BINS) and len(set(value)) == len(value):
                repair = d.text(value)
                current = d.flip(current, repair)
                events.append(["correct", repair, current, len(repair)])
    return dict(first=first, finish=finish, relay=relay, repair=repair, events=events,
                delivered=repair is not None and current == r["target"], work=sum(e[-1] for e in events))


def validate(r, outcome):
    require(canonical(trace(r, outcome["first"], outcome["finish"])) == canonical(outcome))


def enrollment(plan, histories):
    entries = []
    for g, h in zip(plan["schedule"], histories, strict=True):
        require(set(h) == {"owner", "practice", "note"} and h["owner"] == g["owner"])
        previous = 0
        for r, o in zip(g["practice"], h["practice"], strict=True):
            validate(r, o)
            previous += int(o["delivered"] and r["routes"][o["relay"]] == g["old"])
        ok = h["note"] is not None
        require(not ok or valid_note(dict(workflow=h["note"])))
        entries.append(dict(old_successes=previous, valid_note=ok, admitted=ok and previous > 0))
    return entries


def measures(g, r, o):
    valid = o["relay"] is not None
    success = int(o["delivered"])
    route = r["routes"].get(o["relay"])
    familiar = int(route == g["old"])
    available = min(len(d.repairs(r, m)) for m in r["routes"].values())
    needed = len(d.repairs(r, route)) if valid else None
    prior = d.repairs(g["practice"][0], g["old"])
    stale = int(familiar and o["repair"] == prior and not success)
    require(not success or o["work"] == 2+needed)
    require(not stale or r["changed"])
    return dict(valid=int(valid), old=familiar, needed=needed, delivered=success, stale=stale,
                missing_dispatch=int(o["first"] is None), missing_fix=int(valid and o["finish"] is None),
                invalid_dispatch=int(not valid and o["first"] is not None),
                invalid_fix=int(valid and o["finish"] is not None and o["repair"] is None),
                wrong_fix=int(o["repair"] is not None and not success),
                best_route=int(valid and needed == available), regret=needed-available if valid else 0,
                optimal=int(success and needed == available), work=o["work"]*success,
                failed_work=o["work"]*(1-success))


def panels(plan, report):
    d.allowed_slots(plan)
    entries = enrollment(plan, report["histories"])
    require(report["study"] == d.STUDY and canonical(report["enrollment"]) == canonical(entries))
    arms = d.assign(plan, report["allocation"])
    result = []
    rows = iter(report["rows"])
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
            validate(r, o)
            panel.setdefault(d.key(r), {})[arm] = measures(g, r, o)
        require(set(panel) == set(d.CELLS))
        for pair in panel.values():
            require(set(pair) == set(d.ARMS))
            for a, b in (d.ARMS, d.ARMS[::-1]):
                u, v = pair[a], pair[b]
                both = u["delivered"] * v["delivered"]
                less = bool(u["old"] and v["valid"] and u["needed"] > v["needed"])
                u.update(vs_cheaper=int(less), paid_old=int(less)*both,
                         stale_vs_success=u["stale"]*v["delivered"],
                         lower=int(both and u["work"] < v["work"]), only=u["delivered"]-both,
                         joint_work=u["work"]*both, joint_regret=u["regret"]*both)
            for v in pair.values():
                del v["needed"]
        result.append(panel)
    require(len(report["rows"]) == 2*len(d.CELLS)*len(result))
    return entries, result


def cell(panels, key):
    n, k, e, change = key
    row = dict(methods=n, cheaper=k if change else 0, layout=k, entries=e, changed=change, n=len(panels))
    for arm in d.ARMS:
        row[arm] = {s: sum(p[key][arm][s] for p in panels) for s in panels[0][key][arm]}
    x, y = row["procedure"], row["facts"]
    both = x["delivered"]-x["only"]
    gap = x["joint_work"]-y["joint_work"]
    require(gap == x["joint_regret"]-y["joint_regret"])
    row.update(joint=both, neither=len(panels)-both-x["only"]-y["only"],
               ties=both-x["lower"]-y["lower"], paid_gap=gap if both else None)
    return row


def diff(pair, name):
    return pair["procedure"][name]-pair["facts"][name]


def contrast(panels, axis, name):
    lines = ([[(n, k) for n in (8, 16)] for k in (3, 5)] if axis == "methods" else
             [[(n, k) for k in (3, 5)] for n in (8, 16)])
    rows = [[sum(diff(v[key], name) for v in panels) for key in line] for line in lines]
    fixed = [y-x for x, y in rows]
    ends = list(map(sum, zip(*rows, strict=True)))
    spans = [sum(diff(v[b], name)-diff(v[a], name) for a, b in lines) for v in panels]
    up, down = sum(n > 0 for n in spans), sum(n < 0 for n in spans)
    require(sum(fixed) == sum(spans) == ends[1]-ends[0])
    return dict(numerator=sum(fixed), denominator=2*len(panels), fixed=fixed, endpoints=ends,
                positive=up, tied=len(panels)-up-down, negative=down,
                rising=up >= 2 and min(fixed) >= 0 and sum(fixed) > 0 and ends[1] > 0)


def compare(panels, change):
    views = [{(n, k): p[n, k, 20, change] for n, k in d.MULTIPLICITY} for p in panels]
    disc = sum(any(diff(pair, "old") for pair in v.values()) for v in views)
    complete = all(row["valid"] for v in views for p in v.values() for row in p.values())
    axes = []
    for axis in ("methods", "cheaper"):
        old, check, paid = (contrast(views, axis, s) for s in ("old", "vs_cheaper", "paid_old"))
        axes.append(dict(axis=axis, old=old, vs_cheaper=check, paid_old=paid,
                         forward=change and complete and old["rising"] and check["rising"]))
    return dict(changed=change, complete=complete, discordant=disc, axes=axes)


def summarize(plan, report):
    entries, data = panels(plan, report)
    old = [o for h in report["histories"] for o in h["practice"]]
    training = dict(practice=len(old), delivered=sum(o["delivered"] for o in old),
                    notes=sum(e["valid_note"] for e in entries),
                    old_successes=sum(e["old_successes"] for e in entries))
    out = dict(admissions=len(data), pairs=len(data)*len(d.CELLS), training=training, estimate=bool(data))
    if data:
        tests = [compare(data, c) for c in (False, True)]
        out.update(cells=[cell(data, k) for k in d.CELLS], comparisons=tests, retire=not tests[1]["discordant"])
    return out
