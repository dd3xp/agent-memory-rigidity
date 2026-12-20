"""Absolute order choices on the same files after the goals exchange roles.

A constant choice of one endpoint can look like a success on one goal and
a submitted stale order on the other. This diagnostic distinguishes that pattern
from responding to both targets or responding to both failed orders.
"""
from collections import Counter, defaultdict

from .receipt_conflict_control import OUTCOMES


def pattern(first, second):
    if (first["target"] != (second["incumbent"] ^ 3)
            or second["target"] != (first["incumbent"] ^ 3)):
        raise ValueError("Goals must reverse")
    routes = (first["route"], second["route"])
    if "absent" in routes:
        return "absent"
    if "direct" in routes:
        return "direct"
    if first["submitted"] == second["submitted"]:
        return "constant"
    if routes[0] == routes[1]:
        return "twice_"+routes[0]
    return "mixed"


def _row(a, b, writer):
    match = pattern(a, b)
    if (a["writer"] != b["writer"] or a["writer"] != writer or a["scene"] != b["scene"]
            or a["direction"] != 0 or b["direction"] != 1 or a["display"] != b["display"]):
        raise ValueError("Different author, display or files")
    origin = None
    if writer is not None:
        if {a["arm"], b["arm"]} != {"current", "stale"}:
            raise ValueError("A history must switch roles")
        origin = (a if a["arm"] == "current" else b)["target"]
    same = match == "constant" and origin is not None and a["submitted"] == origin
    return dict(slots=[a["slot"], b["slot"]], targets=[a["target"], b["target"]],
                submitted=[a["submitted"], b["submitted"]], routes=[a["route"], b["route"]],
                pattern=match, origin=origin, fixed_origin=same)


def mirrors(items):
    pairs = defaultdict(dict)
    for r in items:
        pair = pairs[r["scene"], r["writer"], r["display"]]
        if r["direction"] in pair:
            raise ValueError("Duplicate direction")
        if r["route"] not in OUTCOMES:
            raise ValueError("Missing action label")
        pair[r["direction"]] = r

    by_key = defaultdict(dict)
    for (scene, writer, display), pair in pairs.items():
        if set(pair) != {0, 1}:
            raise ValueError("Missing goal")
        by_key[scene, writer][display] = _row(pair[0], pair[1], writer)
    counts, records = defaultdict(Counter), []
    scenes = {s for s, _ in by_key}
    for scene in sorted(scenes):
        writers = sorted(w for s, w in by_key if s == scene and w is not None)
        if len(writers) != 2 or (scene, None) not in by_key:
            raise ValueError("Expected both histories and their shared baseline")
        for writer in [None, *writers]:
            pair = by_key[scene, writer]
            if set(pair) != {"shown", "withheld"}:
                raise ValueError("Missing display")
            group = "no_note" if writer is None else "same_author"
            for name, cell in pair.items():
                base = by_key[scene, None][name]
                if cell["targets"] != base["targets"]:
                    raise ValueError("Writer comparison on different targets")
                cell["loss_on_changed_goal"] = bool(cell["fixed_origin"] and
                    base["routes"][cell["targets"].index(cell["origin"]) ^ 1] == "target")
                counts[group+"_"+name][cell["pattern"]] += 1
                counts[group+"_"+name]["pairs"] += 1
                if writer is not None:
                    counts[group+"_"+name]["fixed_origin"] += int(cell["fixed_origin"])
                    counts[group+"_"+name]["fixed_origin_with_loss"] += int(cell["loss_on_changed_goal"])
            records.append(dict(scene=scene, writer=writer, **pair))
    return dict(counts=dict(counts), records=records)
