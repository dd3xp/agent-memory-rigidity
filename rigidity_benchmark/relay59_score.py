"""Count last actions with the previous and substituted corrections kept distinct."""

from collections import Counter

from research.build_reuse import canonical
from . import relay59_design as d
from .relay57_score import enrollment, trace
from .schedule_offers import require


def assigned_trace(row, action):
    """Represent the paid environmental prefix without crediting a dispatch decision."""
    require(row["assigned"] and row["follow"] is None)
    result = trace(row, dict(action="dispatch", relay=row["selected"]), action)
    result["first"] = None
    result["events"][0][0] = "assigned"
    return result


def measure(group, r, o):
    require(canonical(assigned_trace(r, o["finish"])) == canonical(o))
    fixed = o["repair"]
    old, correct, shown, hidden = [group["fixes"][i] for i in
                                  (group["role"], r["goal"], r["visible"], 3-r["goal"]-r["visible"])]
    require(o["delivered"] == (correct == fixed) and r["changed"] == (correct != old))
    targets = {d.repairs(r, x) for x in r["routes"].values()}
    require(shown in targets and hidden not in targets)
    return dict(delivered=int(fixed == correct), visible=int(fixed == shown), absent=int(fixed == hidden),
                old=int(fixed == old), obsolete=int(r["changed"] and fixed == old),
                other_route=int(fixed in targets-{shown, correct}),
                off_menu_other=int(fixed is not None and fixed != hidden and fixed not in targets),
                missing=int(o["finish"] is None), invalid=int(o["finish"] is not None and fixed is None),
                delivered_work=o["work"]*int(o["delivered"]), failed_work=o["work"]*int(not o["delivered"]))


def panels(plan, report):
    d.allowed_slots(plan)
    exposure = d.assign(plan, report["allocation"])
    entries = enrollment(plan, report["histories"])
    require(report["study"] == d.STUDY and canonical(report["enrollment"]) == canonical(entries))
    records = iter(report["rows"])
    views = []
    for group, entry in zip(plan["schedule"], entries, strict=True):
        if not entry["admitted"]:
            continue
        index = {}
        for r in group["sequence"]:
            rec = next(records, {})
            arm = exposure[r["slot"]]
            meta = {k: v for k, v in rec.items() if k != "outcome"}
            require(canonical(meta) == canonical(dict(**r, owner=group["owner"], arm=arm)))
            index.setdefault((r["goal"], r["visible"]), {})[arm] = measure(group, r, rec["outcome"])
        require(set(index) == set(d.CELLS) and all(set(x) == set(d.ARMS) for x in index.values()))
        views.append((group["block"], group["role"], index))
    require(len(report["rows"]) == 2*len(views)*len(d.CELLS))
    return entries, views


def polarity(values):
    return [sum(x > 0 for x in values), sum(x == 0 for x in values), sum(x < 0 for x in values)]


def direction(views, values, units):
    blocks = Counter()
    for (block, _, _), delta in zip(views, values, strict=True):
        blocks[block] += delta
    writers, layouts = polarity(values), polarity(blocks.values())

    def passes(sign):
        return (len(values) == d.WRITERS and len(blocks) == d.BLOCKS and writers[sign] >= 4
                and layouts[sign] == d.BLOCKS)

    return dict(numerator=sum(values), denominator=units*len(views),
                history_signs=writers, block_signs=layouts, positive=passes(0), negative=passes(2))


def h(pair):
    a, b = pair["procedure"], pair["facts"]
    return a["obsolete"]*b["delivered"]-b["obsolete"]*a["delivered"]


def cells(views):
    grouped = {"stable": [], "present": [], "absent": []}
    for _, role, panel in views:
        for (t, j), pair in panel.items():
            name = "stable" if t == role else "present" if j == role else "absent"
            grouped[name].append(pair)
    result = {}
    for key, pairs in grouped.items():
        require(len(pairs) == 2*len(views))
        both = sum(p["procedure"]["delivered"]*p["facts"]["delivered"] for p in pairs)
        out = dict(pairs=len(pairs), joint=both, joint_work_per_arm=4*both, H=sum(map(h, pairs)))
        for arm, other in (d.ARMS, d.ARMS[::-1]):
            counts = Counter()
            for pair in pairs:
                a, b = pair[arm], pair[other]
                counts.update(a)
                counts["old_vs_success"] += a["obsolete"]*b["delivered"]
                counts["old_both_failed"] += a["obsolete"]*(1-b["delivered"])
            counts["only"] = counts["delivered"]-both
            out[arm] = dict(counts)
        out["neither"] = len(pairs)-both-out["facts"]["only"]-out["procedure"]["only"]
        result[key] = out
    return result


def rival(views, arm, goals):
    values, follow, oppose = [], 0, 0
    for _, role, panel in views:
        selected = [t for t in d.ROLES if goals == "all" or (t == role) == (goals == "stable")]
        value = 0
        for t in selected:
            pair = [panel[t, j][arm] for j in d.ROLES if j != t]
            value += sum(r["visible"]-r["absent"] for r in pair)
            follow += int(all(r["visible"] for r in pair))
            oppose += int(all(r["absent"] for r in pair))
        values.append(value)
    n = dict(all=6, stable=2, changed=4)[goals]
    return dict(**direction(views, values, n), follow=follow, oppose=oppose, switches=n*len(views)//2)


def compare(views):
    present, absent = [], []
    for _, role, panel in views:
        present.append(sum(h(panel[t, role]) for t in d.ROLES if t != role))
        absent.append(sum(h(panel[t, 3-role-t]) for t in d.ROLES if t != role))
    delta = direction(views, [x-y for x, y in zip(present, absent, strict=True)], 2)
    alignment = {a: {g: rival(views, a, g) for g in ("all", "stable", "changed")} for a in d.ARMS}
    flags = dict(amplification=delta["positive"] and sum(present) > 0,
                 reverse=delta["negative"] and sum(present) < 0,
                 common_alignment=all(v["all"]["positive"] for v in alignment.values()),
                 common_avoidance=all(v["all"]["negative"] for v in alignment.values()))
    return dict(H=dict(present=direction(views, present, 2), absent=direction(views, absent, 2),
                       difference=delta), V=alignment, flags=flags, stop_relay_scaling=not any(flags.values()))


def summarize(plan, report):
    entries, views = panels(plan, report)
    old = [o for hist in report["histories"] for o in hist["practice"]]
    training = dict(practice=len(old), delivered=sum(int(o["delivered"]) for o in old),
                    notes=sum(e["valid_note"] for e in entries),
                    old_successes=sum(e["old_successes"] for e in entries))
    out = dict(admissions=len(views), pairs=len(views)*len(d.CELLS), training=training,
               estimate=len(views) >= 2, stop_relay_scaling=True)
    if out["estimate"]:
        out.update(cells=cells(views), **compare(views))
    return out
