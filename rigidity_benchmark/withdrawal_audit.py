"""Independent check of v17 policy accounting from observable action receipts.

This checks published trace arithmetic, not the hidden model responses. It does
not call the policy selector, graph simulator or primary test implementation.
"""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from pathlib import Path
import csv

from .runner import load, save


METHODS = ("bare", "once", "gate", "always")
RULES = {"A": "replay_then_select", "B": "select_then_replay"}
MENUS = (("shared", 1), *((k, n) for n in range(2, 5) for k in ("distinct", "copies")))


def signs(deltas):
    """Count the two tails by convolution. Equal outcomes have no random sign."""
    ways = {0: 1}
    for delta in deltas:
        if delta:
            new = Counter()
            for value, count in ways.items():
                new[value+1] += count
                new[value-1] += count
            ways = new
    threshold = abs(sum(deltas))
    extreme = sum(n for k, n in ways.items() if abs(k) >= threshold)
    total = sum(ways.values())
    return extreme, total, Fraction(extreme, total)


def path(episode, method):
    edges = [episode["prefix"]]
    branches = episode["branches"]
    if branches:
        with_note = method != "bare" and "note" in branches
        branch = branches["note" if with_note else "bare"]
        edges.append(branch["second"])
        if branch["finals"]:
            events = edges[-1]["result"]["trace"]
            receipt = events[-1] if events else {}
            trigger = (receipt.get("action") == ["publish"] and receipt["status"] == "rejected"
                       and receipt.get("reason") == "incorrect_release")
            hide = method == "once" or (method == "gate" and trigger)
            last = ("withdraw" if hide else "keep") if with_note else "bare"
            edges.append(branch["finals"][last])
    if not edges[-1]["stop"] or any(e["stop"] for e in edges[:-1]):
        raise ValueError("Not a complete trajectory")
    return edges


def read_path(e, method, saved):
    edges = path(e, method)
    events = [a for edge in edges for a in edge["result"]["trace"]]
    ops = [a for a in events if a["status"] == "materialized"]
    catalog = 768*sum(a["status"] == "catalog_inspected" for a in events)
    reads = sum(a["charged_bytes"] for a in events if a["status"] == "read")
    fees = 256*len(ops)
    ok = int(bool(events) and events[-1]["status"] == "published")
    result = edges[-1]["result"]
    if (ok != result["exact"] or ok != (edges[-1]["stop"] == "published")
            or ok and events[-1]["action"] != ["publish"]
            or (catalog, reads, fees) != (result["catalog_bytes"], result["artifact_bytes"], result["operation_work"])
            or saved != dict(delivered=ok, work=reads+fees+catalog, actions=len(events), stop=edges[-1]["stop"])):
        raise ValueError("Terminal receipt, action count or cost mismatch")
    first = ops[0] if ops else None
    order = ("none" if first is None else
             "right" if first["action"][1] == RULES[e["current"]] else "wrong")
    return dict(folder=e["folder"], block=e["block"], learned=e["learned"], current=e["current"],
                condition="stable" if e["current"] == e["learned"] else "changed",
                menu=e["panel"], width=e["level"], policy=method, delivered=ok, actions=len(events),
                first_order=order, first_method=first["action"][0] if first else "",
                workspace=first["state"]["workspace"] if first else "",
                operations=len(ops), publishes=sum(a["action"] == ["publish"] for a in events),
                work=reads+catalog+fees, reads=reads, catalog=catalog, fees=fees, stop=edges[-1]["stop"])


def audit(episodes, assigned, scores):
    grid = {(b, r, p, n) for b in range(1, 9) for r in RULES for p, n in MENUS}
    rows = []
    by_block = {}
    for e, item in zip(episodes, assigned, strict=True):
        key = (e["block"], e["current"], e["panel"], e["level"])
        if (key not in grid or e["learned"] not in RULES
                or by_block.setdefault(e["block"], e["learned"]) != e["learned"]
                or any(item[k] != e[k] for k in ("folder", "block", "learned", "current", "panel", "level"))
                or item["changed"] != (e["current"] != e["learned"])):
            raise ValueError("Duplicated or inconsistent assignment")
        grid.remove(key)
        rows.extend(read_path(e, p, item[p]) for p in METHODS)
    if grid or Counter(by_block.values()) != {"A": 4, "B": 4} or len({r["folder"] for r in rows}) != 112:
        raise ValueError("Incomplete matched grid")
    checked = {}
    for world in ("stable", "changed"):
        groups = {}
        for p in METHODS:
            subset = [r for r in rows if r["condition"] == world and r["policy"] == p]
            groups[p] = {r["folder"]: r for r in subset}
            counts = {k: sum(r[k] for r in subset) for k in ("delivered", "work", "actions")}
            if len(subset) != 56 or counts != scores[world]["totals"][p]:
                raise ValueError("Incorrect policy totals")
            checked.setdefault(world, {})[p] = counts | dict(
                first=dict(Counter(r["first_order"] for r in subset)),
                first_by_delivery=dict(Counter(r["first_order"]+"/"+str(r["delivered"]) for r in subset)),
                no_publish=sum(r["publishes"] == 0 for r in subset),
                failed_work=sum(r["work"] for r in subset if not r["delivered"]),
                **{k: sum(r[k] for r in subset) for k in ("reads", "catalog", "fees")})
        d = [r["delivered"]-groups["always"][k]["delivered"] for k, r in groups["gate"].items()]
        joint = [(r, groups["always"][k]) for k, r in groups["gate"].items()
                 if r["delivered"] and groups["always"][k]["delivered"]]
        checked[world]["both_delivered"] = dict(n=len(joint), gate_work=sum(a["work"] for a, _ in joint),
                                                always_work=sum(b["work"] for _, b in joint))
        if world == "changed":
            a, b, probability = signs(d)
            test = dict(wins=d.count(1), losses=d.count(-1), ties=d.count(0), net=sum(d),
                        extreme=a, permutations=b, p_two_sided=float(probability),
                        supports_improvement=bool(sum(d) > 0 and probability < Fraction(1, 20)))
            if any(scores["primary"][k] != v for k, v in test.items()):
                raise ValueError("Primary contrast or sign distribution differs")
            checked["primary"] = test
    return rows, checked


def export(release, output):
    source = release/"analysis"
    rows, summary = audit(load(release/"result.json")["episodes"], load(source/"assignments.json"),
                          load(source/"scores.json"))
    output.mkdir(parents=True, exist_ok=False)
    with (output/"paths.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    save(output/"check.json", summary)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.release, args.output)
