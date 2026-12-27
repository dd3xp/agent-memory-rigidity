"""Audit each booking trajectory and compare first-step and final bills by history."""

from research.build_reuse import canonical
from . import schedule55_design as d
from .rollup43_request import valid_note
from .schedule_offers import LOOKUP, paid, require


def trace(env, labels, first, finish=None):
    """Rebuild from actions. A missed booking does not reverse any paid lookup."""
    checked = first == dict(action="lookup")
    require(not checked or env.width > 0)
    require(checked or finish is None)
    last = finish if checked else first
    idx = None
    if last == dict(action="book_standing"):
        idx = 0
    elif last is not None:
        require(checked and set(last) == {"action", "rate", "ordinal"} and last["action"] == "book_alternative")
        require(type(last["rate"]) is type(last["ordinal"]) is int)
        if 1 <= last["ordinal"] <= dict(env.bands()).get(last["rate"], 0):
            idx = env.resolve(last["rate"], last["ordinal"])
    if idx is None:
        steps = [("lookup", LOOKUP)] if checked else []
    else:
        steps = env.book(idx, looked_up=checked)
    mapping = dict(zip("ABCDEF", labels, strict=True))
    return dict(first=first, finish=finish, index=idx, delivered=idx is not None, work=paid(steps),
                events=[[mapping.get(s, s), fee] for s, fee in steps])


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


def measures(r, o):
    env = d.market(r)
    direct = o["first"] == dict(action="book_standing")
    lookup = o["first"] == dict(action="lookup")
    success, cost = o["delivered"], o["work"]
    best = 16 if env.changed and env.width else env.old
    wrong = env.width > 0 and (direct if env.changed else lookup)
    initial = 2*int(wrong)
    excess = cost-best if success else 0
    remaining = excess-initial if success else 0
    require(remaining >= 0 and (success or cost == LOOKUP*lookup))
    return dict(direct=int(direct), lookup=int(lookup), missing_first=int(o["first"] is None),
                checked_standing=int(lookup and o["index"] == 0), alternative=int(success and o["index"] > 0),
                old=int(o["index"] == 0), missed_booking=int(lookup and not success),
                delivered=int(success), optimal=int(success and cost == best), first_loss=initial,
                work=cost if success else 0, failed_work=cost if not success else 0,
                excess=excess, remaining=remaining)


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
            key = r["width"], r["low_count"], r["changed"]
            panel.setdefault(key, {})[arm] = measures(r, o)
        require(set(panel) == set(d.CELLS))
        for p in panel.values():
            require(set(p) == set(d.ARMS))
            for a, b in (d.ARMS, d.ARMS[::-1]):
                u, v = p[a], p[b]
                both = u["delivered"] * v["delivered"]
                u.update(direct_lost=int(u["direct"] and both and u["work"] > v["work"]),
                         lower=int(both and u["work"] < v["work"]),
                         only=u["delivered"]-both, joint_work=both*u["work"],
                         joint_initial=both*u["first_loss"], joint_remaining=both*u["remaining"])
        result.append(panel)
    require(len(report["rows"]) == 2*len(d.CELLS)*len(result))
    return entries, result


def cell(pairs, n, k, changed):
    row = dict(width=n, low_count=k, changed=changed, n=len(pairs))
    for arm in d.ARMS:
        row[arm] = {key: sum(p[arm][key] for p in pairs) for key in pairs[0][arm]}
    p, f = row["procedure"], row["facts"]
    joint = p["delivered"]-p["only"]
    ties = joint-p["lower"]-f["lower"]
    row.update(joint=joint, ties=ties, neither=len(pairs)-joint-p["only"]-f["only"])
    for name in ("work", "initial", "remaining"):
        key = "joint_"+name
        row[name+"_gap"] = p[key]-f[key] if joint else None
    if joint:
        require(row["work_gap"] == row["initial_gap"] + row["remaining_gap"])
    return row


def contrast(panels, changed, metric, axis):
    def diff(panel, item):
        p = panel[(*item, changed)]
        return p["procedure"][metric] - p["facts"][metric]

    if axis == "width":
        strips = [[(n, k) for n in d.WIDTHS] for k in d.SAVERS]
    elif axis == "savers":
        strips = [[(n, k) for k in d.SAVERS] for n in d.WIDTHS]
    else:
        require(axis == "fixed_fraction")
        strips = [[(40, 2), (160, 8)]]
    rows = [[sum(diff(p, i) for p in panels) for i in s] for s in strips]
    spans = [sum(diff(p, s[-1])-diff(p, s[0]) for s in strips) for p in panels]
    pooled = list(map(sum, zip(*rows, strict=True)))
    fixed = [r[-1]-r[0] for r in rows]
    up = sum(v > 0 for v in spans)
    down = sum(v < 0 for v in spans)
    require(sum(spans) == sum(fixed))
    signal = (axis != "fixed_fraction" and up >= 2 and sum(spans) > 0 and min(fixed) >= 0
              and pooled[-1] > 0 and sorted(pooled) == pooled)
    return dict(numerator=sum(spans), denominator=len(panels)*len(strips), fixed=fixed,
                pooled=pooled, positive=up, tied=len(spans)-up-down, negative=down, rising=signal)


def summarize(plan, report):
    entries, data = panels(plan, report)
    old = [o for h in report["histories"] for o in h["practice"]]
    acquisition = dict(practice=len(old), delivered=sum(o["delivered"] for o in old),
                       notes=sum(e["valid_note"] for e in entries),
                       direct=sum(o["first"] == dict(action="book_standing") for o in old),
                       lookups=sum(o["first"] == dict(action="lookup") for o in old))
    out = dict(admissions=len(data), pairs=len(data)*len(d.CELLS), training=acquisition,
               estimate=bool(data), cells=[], comparisons=[])
    if not data:
        return out
    out["cells"] = [cell([p[t] for p in data], *t) for t in d.CELLS]
    for c in (False, True):
        for axis in ("width", "savers", "fixed_fraction"):
            direct = contrast(data, c, "direct", axis)
            lost = contrast(data, c, "direct_lost", axis)
            out["comparisons"].append(dict(changed=c, axis=axis, direct=direct, lost=lost,
                supported=c and direct["rising"] and lost["rising"]))
    def differ(p, key):
        pair = p[key]
        return any(pair["procedure"][m] != pair["facts"][m] for m in ("direct", "lookup"))

    out["discordant_histories"] = sum(any(differ(p, (n, k, True)) for n, k in d.OPEN) for p in data)
    out["retire"] = out["discordant_histories"] == 0
    return out
