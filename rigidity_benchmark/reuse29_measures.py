"""Descriptive contrasts for the registered v29 endpoint. No secondary hypothesis tests."""
from collections import Counter, defaultdict

from .reuse29_design import ARMS
from .selective_reuse_control import CHANGED, STATES


def part(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[str(key(row))].append(row)
    return groups


def movements(pairs, f):
    """Rows are always facts. Columns are always the same facts plus a workflow."""
    return dict(sorted(Counter(f'{f(pair["facts"])} -> {f(pair["note"])}' for pair in pairs).items()))


def arm_summary(items):
    good = [r for r in items if r["delivered"]]
    bad = [r for r in items if not r["delivered"]]
    wasted = sum(r["excess"] for r in good)
    cost = sum(r["work"] for r in items)
    failed = sum(r["work"] for r in bad)
    if cost != sum(r["minimum"] for r in good) + wasted + failed:
        raise ValueError("Actual charges disagree")
    if len(good) != sum(r["explicit_target"] + r["equivalent"] for r in items):
        raise ValueError("Acceptance rule is inconsistent")
    verified = [r for r in items if r["minimum"] == 0]
    return dict(n=len(items), delivered=len(good), efficient=sum(r["efficient"] for r in items),
                direct=sum(r["route"] == "direct" for r in items),
                routes=dict(Counter(r["route"] for r in items)),
                methods=dict(Counter(r["last_method"] or "none" for r in items)),
                terminal=dict(Counter(r["terminal"] for r in items)),
                explicit_target=sum(r["explicit_target"] for r in items),
                equivalent=sum(r["equivalent"] for r in items),
                eligible_to_reuse=len(verified),
                lost_valid_candidate=sum(r["first_loss"] in ("read", "reset") for r in verified),
                unnecessary_rebuilds=sum(r["route"].startswith("rebuilt") for r in verified),
                rejected=sum(r["rejected"] for r in items),
                no_product=sum(r["submitted"] is None for r in items),
                failed=len(bad), failed_zero_work=sum(r["work"] == 0 for r in bad),
                failed_work=failed, excess_on_deliveries=wasted, work=cost, with_prefix=cost+13056*len(items),
                actions=sum(r["executed"] for r in items),
                needs_pipe=sum(r["pipe_required"] for r in items),
                first_loss=dict(Counter(r["first_loss"] or "no_edge" for r in bad+good if not r["efficient"])))


def outcome(r):
    if r["efficient"]:
        return "efficient"
    if r["delivered"]:
        return "excess"
    return "wrong_product" if r["submitted"] is not None else "missing"


def paired(pairs):
    return dict(n=len(pairs), outcomes=movements(pairs, outcome), routes=movements(pairs, lambda r: r["route"]),
                **{a: arm_summary([p[a] for p in pairs]) for a in ARMS})


def joint(panels):
    """One comparison per eligible history times method count. Preserve both sorts of ties."""
    cells = Counter((p["joint"]["facts"], p["joint"]["note"]) for p in panels)
    count = {a: sum(p["joint"][a] for p in panels) for a in ARMS}
    legs = {k: {a: sum(p[k][a]["efficient"] for p in panels) for a in ARMS} for k in CHANGED}
    return dict(n=len(panels), both=cells[1, 1], neither=cells[0, 0], facts_only=cells[1, 0],
                note_only=cells[0, 1], net=count["facts"]-count["note"], **count, **legs)


def pattern(r, a):
    x, y = (r[k][a]["efficient"] for k in CHANGED)
    return ("neither", "critical", "tolerated", "both")[int(y)+2*int(x)]


def stratify(items, stats, rows):
    panels = stats["mirrors"]
    total = joint(panels)
    if any(total[k] != stats["registered"][k] for k in ("n", "facts_only", "note_only", "net")):
        raise ValueError("Inconsistent primary denominator")
    if [r["slot"] for r in items] != [r["slot"] for r in rows]:
        raise ValueError("Different paths")
    units = defaultdict(dict)
    for r in items:
        pair = units[r["owner"], r["width"], r["kind"]]
        if r["arm"] in pair:
            raise ValueError("Duplicate arm")
        pair[r["arm"]] = r
    if len(units) != 3*len(panels) or any(set(p) != set(ARMS) for p in units.values()):
        raise ValueError("Missing partner")
    by_kind = {k: paired([v for (_, _, label), v in units.items() if label == k]) for k in STATES}
    attrs = {k: (lambda p, k=k: p[k]) for k in
             ("owner", "target", "source", "width", "arm_first", "world_first", "window")}
    attrs["side"] = lambda p: {1: "west", 2: "east"}[p["source"] ^ p["target"]]
    attrs["timing"] = lambda p: "first_half" if p["window"] <= 4 else "second_half"
    groups = {k: {v: joint(arr) for v, arr in part(panels, key).items()} for k, key in attrs.items()}
    leave = {str(i): joint([p for p in panels if p["owner"] != i]) for i in sorted({p["owner"] for p in panels})}
    bands = [{a: pattern(r, a) for a in ARMS} for r in panels]
    return dict(joint=total, adaptive_patterns=movements(bands, str), all=paired(list(units.values())),
                kinds=by_kind, strata=groups, omit_owner=leave)
