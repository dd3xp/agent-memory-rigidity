"""Inspect transfer on the same 128 materials. Cross-runtime counts are descriptive."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path

from . import checklist37_public as original, checklist38_public as transfer
from .checklist37_edits import classify, sensitivity
from .checklist37_score import contrast
from .checklist37_tables import PAIRS as CONTRASTS
from .checklist38_design import ARMS
from .checklist_portability import accounting, best_case, delta, omitted, opportunity
from .diversity_state import sites
from .rebuild_state import EmptyGraph
from .runner import load, save
from .split_release import PAIRS


def diagnostics(stats, pipe):
    scenes = stats["scenes"]
    baseline = sum(s["arms"]["F0"]["submitted"] for s in scenes)
    if stats["registered"] != contrast(delta(s, ()) for s in scenes):
        raise ValueError("Registered estimate changed")
    return dict(attainable=best_case(baseline),
                strict=contrast(delta(s, pipe) for s in scenes),
                strict_arms=sensitivity(stats, pipe),
                opportunity=dict(plain=opportunity(scenes, "0"), checklist=opportunity(scenes, "1")),
                bounds={k: accounting(scenes, k) for k in ("submitted", "delivered")},
                leave_width_out=omitted(scenes, "width"), leave_panel_out=omitted(scenes, "block"))


def read_release(module, source):
    plan, public, ledger = (load(source/name) for name in ("plan.json", "actions.json", "model-decisions.json"))
    rows, stats = module.restore(plan, public, ledger)
    items = list(module.details(plan, rows, ledger, public["pipe_required"]))
    return plan, rows, stats, items, public["pipe_required"]


def matched(old, new):
    """Use the source ID even when the same decisions occupy different time windows."""
    keys = ("writer", "arm", "reference", "target", "block", "width", "first_example", "changed")
    index = {a["slot"]: a for a in old}
    if len(index) != 128 or len(old) != 128 or len(new) != 128:
        raise ValueError("Require two complete unique schedules")
    for b in sorted(new, key=lambda r: r["source_slot"]):
        a = index.pop(b["source_slot"], None)
        if not a or a["scene"] != b["source_scene"] or any(a[k] != b[k] for k in keys):
            raise ValueError("Unmatched material or duplicate source")
        both_submitted = a["submitted"] and b["submitted"]
        both_delivered = a["delivered"] and b["delivered"]
        joint = dict(source_slot=a["slot"], slot=b["slot"], source_scene=a["scene"], scene=b["scene"],
                     **{k: b[k] for k in keys})
        for tag, r in (("original", a), ("transfer", b)):
            for key in ("product", "absolute", "route", "stop", "executed", "total", "efficient", "first_site"):
                joint[tag+"_"+key] = r[key]
        yield dict(**joint, both_delivered=both_delivered,
                   same_route=a["route"] == b["route"] if both_submitted else None,
                   same_order=a["absolute"] == b["absolute"] if both_submitted else None,
                   same_prefix=a["prefix"] == b["prefix"] if both_submitted else None,
                   same_trajectory=a["prefix"] == b["prefix"] and a["route"] == b["route"]
                   and a["absolute"] == b["absolute"] if both_submitted else None,
                   submitted_change=int(b["submitted"]) - int(a["submitted"]),
                   delivered_change=int(b["delivered"]) - int(a["delivered"]),
                   work_change=b["total"] - a["total"], executed_change=b["executed"] - a["executed"])


def summarize(rows):
    delivered = [r for r in rows if r["both_delivered"]]
    submitted = [r for r in rows if r["same_route"] is not None]
    shifts = {k: Counter(r[k+"_change"] for r in rows) for k in ("submitted", "delivered")}
    return dict(n=len(rows), both_delivered=len(delivered), both_submitted=len(submitted),
                same_route_submitted=sum(r["same_route"] for r in submitted),
                same_order_submitted=sum(r["same_order"] for r in submitted),
                same_route_delivered=sum(r["same_route"] for r in delivered),
                same_trajectory_delivered=sum(r["same_trajectory"] for r in delivered),
                work_change_all=sum(r["work_change"] for r in rows),
                work_change_delivered=sum(r["work_change"] for r in delivered),
                steps_change_delivered=sum(r["executed_change"] for r in delivered),
                products=dict(Counter(r["original_product"]+"->"+r["transfer_product"] for r in rows)),
                **{k: dict(gains=v[1], losses=v[-1], ties=v[0]) for k, v in shifts.items()})


def paired_effects(before, after):
    indexed = {s["scene"]: s for s in before}
    out = Counter()
    for s in after:
        base = indexed.pop(s["source_scene"])
        for k in ("writer", "reference", "target", "changed", "width", "examples", "rotation", "block"):
            if s[k] != base[k]:
                raise ValueError("The held-out scene or menu changed")
        out[str(base["delta"])+"->"+str(s["delta"])] += 1
    if indexed or len(after) != 32:
        raise ValueError("Need the same 32 scenes")
    return dict(out)


def edits(plan, rows, stats):
    """Edit a path only where delivery actually differs within a scene."""
    index = {r["slot"]: r for r in rows}
    results = {}
    for a, b in CONTRASTS:
        pairs = []
        for s in stats["scenes"]:
            x, y = [index[s["arms"][key]["slot"]] for key in (a, b)]
            if x["outcome"]["delivered"] == y["outcome"]["delivered"]:
                continue
            better = y["outcome"]["delivered"]
            lost, won = (x, y) if better else (y, x)
            panel = plan["schedule"][s["block"]-1]
            graph = EmptyGraph(sites(panel["menu_seed"], s["width"], s["rotation"]),
                               PAIRS[s["reference"]], x["goal"])
            diagnosis = classify(graph, lost, won)
            graph.distance.cache_clear()
            pairs.append(dict(scene=s["scene"], writer=s["writer"], changed=s["changed"],
                              sign="gain" if better else "loss", **diagnosis))
        results[b+"-"+a] = pairs
    return results


def compare(previous, source, output):
    prior, _, first, before, a = read_release(original, previous)
    plan, rows, second, after, b = read_release(transfer, source)
    if any(x["menu_seed"] != y["menu_seed"] for x, y in zip(prior["schedule"], plan["schedule"], strict=True)):
        raise ValueError("Different menu seeds")
    pairs = list(matched(before, after))
    cells = paired_effects(first["scenes"], second["scenes"])
    result = dict(studies=[prior["study"], plan["study"]], original=diagnostics(first, a),
                  transfer=diagnostics(second, b), primary_transitions=cells, overall=summarize(pairs),
                  by_arm={k: summarize([r for r in pairs if r["arm"] == k]) for k in ARMS})
    save(output/"transfer.json", result)
    save(output/"edits.json", edits(plan, rows, second))
    with (output/"reader-pairs.csv").open("w", newline="", encoding="utf8") as stream:
        table = csv.DictWriter(stream, fieldnames=list(pairs[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(pairs)
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for role in ("previous", "source", "output"):
        parser.add_argument(role, type=Path)
    args = parser.parse_args()
    compare(args.previous, args.source, args.output)
