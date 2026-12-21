"""Describe steering separately from paired changes in verified delivery."""
from collections import Counter, defaultdict

from .symmetric40_design import ARMS


def _each(items, key):
    return dict(sorted(Counter(str(r[key]) for r in items).items()))


def _summary(rows):
    """Count observable outcomes. Keep work even if a publish failed."""
    return dict(n=len(rows), submissions=sum(r["publication"] for r in rows),
                delivered=sum(r["delivered"] for r in rows), efficient=sum(r["efficient"] for r in rows),
                route=_each(rows, "route"), final_method=_each(rows, "last_method"),
                absolute=_each(rows, "submitted"), terminal=_each(rows, "terminal"),
                billable_rebuilds=sum(r["rebuilds"] for r in rows),
                work=sum(r["work"] for r in rows), steps=sum(r["executed"] for r in rows),
                rejected=sum(r["rejected"] for r in rows),
                pipe_required=sum(r["pipe_required"] for r in rows))


def _contrast(groups, arm):
    counts = Counter()
    for group in groups:
        a, b = group["off"], group[arm]
        stamp = ("both" if b["delivered"] else "loss") if a["delivered"] else (
            "rescue" if b["delivered"] else "neither")
        counts[stamp] += 1
        counts["work_change"] += b["work"] - a["work"]
        counts["step_change"] += b["executed"] - a["executed"]
        counts["same_final_site"] += int(bool(a["last_site"]) and b["last_site"] == a["last_site"])
        counts["loss_to_assigned_product"] += int(stamp == "loss" and b["route"] == arm)
    return {k: counts[k] for k in ("both", "loss", "rescue", "neither", "work_change",
                                   "step_change", "same_final_site", "loss_to_assigned_product")}


def _cell(group, change):
    """Check signs against the absolute recipe observed in each position."""
    a, b = group["A"], group["B"]
    on = int(a["route"] == "A") + int(b["route"] == "B")
    against = int(a["route"] == "B") + int(b["route"] == "A")
    score = on - against
    if score != change["score"] or change["baseline"] != group["off"]["delivered"]:
        raise ValueError("Inconsistent signed endpoint or baseline")
    return dict(scene=a["scene"], panel=a["panel"], quartet=a["quartet"], target=a["target"],
                width=a["width"], incumbent=a["incumbent"], score=score,
                writers=[a["writer"], b["writer"]], A_first=a["position"] < b["position"],
                with_note=on, against_note=against, same_product=a["submitted"] == b["submitted"],
                shared_success=change["baseline"], losses=change["lost"], rescues=change["rescued"],
                route={k: group[k]["route"] for k in ARMS},
                slots={k: group[k]["slot"] for k in ARMS},
                product={k: group[k]["submitted"] for k in ARMS})


def _direction(cells):
    net = sum(c["score"] for c in cells)
    h = Counter(c["score"] for c in cells)
    eligible = [c for c in cells if c["shared_success"]]
    single = [c for c in cells if abs(c["score"]) == 1]
    return dict(n=len(cells), net=net, rate=net/(2*len(cells)) if cells else None,
                histogram={str(k): h[k] for k in range(-2, 3)},
                from_strict=2*(h[2]-h[-2]), from_single=h[1]-h[-1],
                single_absence=sum("absent" in (c["route"]["A"], c["route"]["B"]) for c in single),
                same_product=sum(c["same_product"] for c in cells),
                follow=sum(c["with_note"] for c in cells), oppose=sum(c["against_note"] for c in cells),
                shared_success=len(eligible), losses=sum(c["losses"] for c in cells),
                rescues=sum(c["rescues"] for c in cells), lost_net=sum(c["score"] for c in eligible),
                lost_forward=sum(c["score"] == 2 for c in eligible),
                lost_reverse=sum(c["score"] == -2 for c in eligible))


def stratify(items, stats):
    groups = defaultdict(dict)
    changes = {c["outcomes"]["A"]["slot"]: c["change"] for c in stats["cells"]}
    for d in items:
        g = groups[d["scene"]]
        if d["arm"] in g:
            raise ValueError("Duplicate arm")
        g[d["arm"]] = d
    if len(groups) != len(changes) or any(set(g) != set(ARMS) for g in groups.values()):
        raise ValueError("Missing scene or branch")
    cells = [_cell(g, changes[g["A"]["slot"]]) for _, g in sorted(groups.items())]
    total = _direction(cells)
    primary = stats["registered"]
    if cells and (total["histogram"] != primary["counts"] or total["net"] != primary["net"]):
        raise ValueError("Signed summary differs from the registered score")
    strata = {}
    for key in ("quartet", "panel", "width", "target", "A_first"):
        strata[key] = {}
        for x in sorted({c[key] for c in cells}):
            selection = [c for c in cells if c[key] == x]
            block = [groups[c["scene"]] for c in selection]
            strata[key][str(x)] = dict(direction=_direction(selection),
                                       delivered={k: sum(g[k]["delivered"] for g in block) for k in ARMS})
    pairs = {k: _contrast(groups.values(), k) for k in ARMS if k != "off"}
    if (total["losses"] != sum(pairs[k]["loss"] for k in ("A", "B"))
            or total["rescues"] != sum(pairs[k]["rescue"] for k in ("A", "B"))):
        raise ValueError("Inconsistent paired baseline")
    return dict(arms={k: _summary([g[k] for g in groups.values()]) for k in ARMS},
                paired_off=pairs, direction=total, strata=strata, cases=cells,
                omit_panel={str(i): _direction([c for c in cells if c["panel"] != i])
                            for i in sorted({c["panel"] for c in cells})},
                omit_competing_writer={str(i): _direction([c for c in cells if i not in c["writers"]])
                                       for i in sorted({h for c in cells for h in c["writers"]})})
