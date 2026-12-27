"""Independent arithmetic verification and matched diagnostic counts. No model calls."""
from research.build_reuse import canonical
from . import amount51_design as d
from .distant49_score import admissions, anchor, trend, verify
from .transfer50_feasibility import BINS, classify


ARMS = ("procedure", "facts")


def panels(plan, report):
    d.allowed_slots(plan)
    entries = admissions(plan, report["histories"])
    if report["study"] != d.STUDY or canonical(entries) != canonical(report["enrollment"]):
        raise ValueError("Enrollment changed")
    arms = d.assign(plan, report["allocation"])
    stream = iter(report["rows"])
    result = []
    for g, entry in zip(plan["schedule"], entries, strict=True):
        if not entry["admitted"]:
            continue
        panel = {}
        for x in g["sequence"]:
            row = next(stream, {})
            name = arms[x["slot"]]
            if canonical({k: v for k, v in row.items() if k != "outcome"}) != canonical(
                    dict(**x, owner=g["owner"], arm=name)):
                raise ValueError("Decision does not match its registered exposure")
            rec = verify(row["outcome"], d.job(g, x), anchor(g))
            rec["bin"] = "absent" if rec["absent"] else classify(g, row)
            rec["exact"] = rec["bin"] not in ("absent", "not_three", "triple_wrong_amount")
            panel.setdefault((x["width"], x["changed"], x["aid"]), {})[name] = rec
        if set(panel) != set(d.CELLS) or any(set(pair) != set(ARMS) for pair in panel.values()):
            raise ValueError("Incomplete history")
        result.append(panel)
    if len(report["rows"]) != 32*len(result):
        raise ValueError("Extra decision")
    return result


def joint(pair):
    return all(pair[k]["delivered"] for k in ARMS)


def gap(pair):
    if not joint(pair):
        raise ValueError("Cannot compare a failed delivery")
    return pair["procedure"]["price"] - pair["facts"]["price"]


def old_gap(pair):
    return int(pair["procedure"]["old"]) - int(pair["facts"]["old"])


def arm_counts(rows):
    counts = {b: sum(r["bin"] == b for r in rows) for b in ("absent", *BINS)}
    return dict(**counts, **{k: sum(a[k] for a in rows) for k in ("old", "optimal", "delivered", "exact")},
                failure_work=sum(a["price"] for a in rows if not a["delivered"]),
                delivered_work=sum(a["price"] for a in rows if a["delivered"]))


def summarize_cell(data, w, changed, aid):
    pairs = [panel[w, changed, aid] for panel in data]
    shared = [p for p, panel in zip(pairs, data, strict=True)
              if joint(p) and joint(panel[w, changed, not aid])]
    both = [p for p in pairs if joint(p)]
    fields = {k: arm_counts([p[k] for p in pairs]) for k in ARMS}
    for key, sign in (("costly_old", 1), ("reverse_costly_old", -1)):
        fields[key] = sum(changed and old_gap(p) == sign and gap(p)*sign > 0 for p in both)
    for k, other in (ARMS, ARMS[::-1]):
        fields[k]["old_vs_failure"] = sum(p[k]["old"] and not p[other]["delivered"] for p in pairs)
    return dict(width=w, changed=changed, aid=aid, n=len(pairs), joint=len(both),
                paid_gap=sum(map(gap, both)) if both else None, common=len(shared),
                common_gap=sum(map(gap, shared)) if shared else None, **fields)


def signs(vals):
    return dict(positive=sum(v > 0 for v in vals), negative=sum(v < 0 for v in vals), tied=vals.count(0))


def slope(data, changed, aid):
    profiles = [[old_gap(p[w, changed, aid]) for w in d.WIDTHS] for p in data]
    totals = [sum(row[i] for row in profiles) for i in range(4)]
    slopes = list(map(trend, profiles))
    return dict(changed=changed, aid=aid, histories=len(data), old_diffs=totals,
                adjacent=[b-a for a, b in zip(totals, totals[1:])], signs=signs(slopes),
                slope_num=sum(slopes), slope_den=10*len(data))


def summarize(plan, report):
    data = panels(plan, report)
    if not data:
        return dict(admissions=0, pairs=0, gate=None, estimate=False, cells=[])
    transitions = [[int(joint(p[w, c, True])) - int(joint(p[w, c, False]))
                    for w, c in d.TASKS] for p in data]
    net = [sum(t) for t in transitions]
    all_tasks = [v for t in transitions for v in t]
    exact = sum(int(p[w, c, True][k]["exact"]) - int(p[w, c, False][k]["exact"])
                for p in data for w, c in d.TASKS for k in ARMS)
    changed_joint = sum(joint(p[w, True, True]) for p in data for w in d.WIDTHS)
    gate = (len(data) >= 2 and signs(net)["positive"] >= 2 and sum(net) > 0
            and exact > 0 and changed_joint >= 2*len(data))
    return dict(admissions=len(data), pairs=len(data)*16, estimate=True, gate=gate,
                joint=signs(all_tasks), histories=signs(net), net_joint=sum(net), net_exact=exact,
                aided_changed_joint=changed_joint, aided_changed_total=len(data)*4,
                cells=[summarize_cell(data, *k) for k in d.CELLS],
                contrasts=[slope(data, c, a) for c in (False, True) for a in (False, True)])
