"""Account for irrevocable spending before a catalog check on three closed panels.

Reads the existing public v2 inspection series, writes only aggregate output to stdout.
No inference that inspection time itself was randomly assigned.
"""

from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[2] / "release-v2-remaining-cost-20261212" / "inspection-series-source.json"
HISTORIES = {"initial": 4, "replication": 8, "fresh": 8}
ARMS = ("facts", "solidified")
WIDTHS = (1, 2, 4, 8)
GAP = 1800
CATALOG = 768


def require(ok):
    if not ok:
        raise ValueError("Not the complete v2 optional catalog comparison")


def timing(row):
    paid = row["legacy_bytes_before_catalog"]
    inspected = row["catalog_inspected"]
    require(type(paid) is int and 0 <= paid <= row["artifact_bytes"])
    require(row["precommitment"] is (paid > 0) and type(inspected) is bool)
    require(row["late_inspection"] is (paid > 0 and inspected))
    require(row["catalog_bytes"] == CATALOG * inspected)
    require(row["total_read_bytes"] == row["artifact_bytes"] + row["catalog_bytes"])
    require(row["memory_exposed"] is (row["arm"] == "solidified"))
    require(row["status"] in {"published", "turn_budget"} and row["exact"] is (row["status"] == "published"))
    if not inspected:
        require(paid > 0)
        return "skip"
    # Rejected attempts have no read charge. We do not assume inspection was action one.
    return "late" if paid else "checked_without_old_charge"


def pairs(records):
    attempts, sources = defaultdict(dict), {}
    for r in records:
        if r["sample"] == "price":  # deliberately reused histories
            continue
        source, history = r["sample"], r["history"]
        require(source in HISTORIES and r["arm"] in ARMS)
        tag = (source, r["cohort"], r["layout"], r["note_hash"], r["price"])
        require(sources.setdefault(history, tag) == tag)
        k = history, r["world"], r["openness"]
        require(r["arm"] not in attempts[k])
        attempts[k][r["arm"]] = r
    require(Counter(item[0] for item in sources.values()) == HISTORIES)
    require(len({item[:2] for item in sources.values()}) == len(sources))
    require(set(attempts) == set(product(sources, ("stable", "changed"), WIDTHS)))
    for arms in attempts.values():
        require(set(arms) == set(ARMS))
        f, p = (arms[a] for a in ARMS)
        require(f["catalog_sha256"] == p["catalog_sha256"])
        require(f["minimum_artifact_bytes"] == p["minimum_artifact_bytes"])
        yield f, p


def charge_floor(paid_old):
    # In v2 a valid release cannot mix workspaces. Even with unlimited decisions,
    # finish-old costs at least optimum+1800, and any other finish discards paid_old.
    return min(paid_old, GAP)


def account(f, p):
    first, second = timing(f), timing(p)
    early = ("late", "skip")
    out = Counter(pairs=1, facts_early=int(first in early), workflow_early=int(second in early),
                  jointly_exact=int(f["exact"] and p["exact"]))
    if not out["jointly_exact"]:
        for side, row in zip(ARMS, (f, p), strict=True):
            if not row["exact"]:
                out[side+"_failed"] += 1
                out[side+"_failed_bytes"] += row["total_read_bytes"]
        return out
    gap = p["total_read_bytes"] - f["total_read_bytes"]
    out.update(total_gap=gap, artifact_gap=p["artifact_bytes"]-f["artifact_bytes"],
               inspection_gap=p["catalog_bytes"]-f["catalog_bytes"],
               more=int(gap > 0), equal=int(gap == 0), less=int(gap < 0))
    require(first == "checked_without_old_charge")
    changed = f["world"] == "changed" and f["openness"] > 1
    minimum = f["minimum_artifact_bytes"]
    if not changed:
        method = "wide" if f["world"] == "stable" else "snapshot"
        require(all(r["workspace"] == method and r["artifact_bytes"] == minimum for r in (f, p)))
    out[second+"_pairs"] += 1
    out[second+"_gap"] += gap
    if changed and second == "late":
        require(f["workspace"] == "snapshot" and f["artifact_bytes"] == minimum)
        paid = p["legacy_bytes_before_catalog"]
        require(p["workspace"] in {"wide", "snapshot"})
        require(gap == (GAP if p["workspace"] == "wide" else paid))
        group = "above" if paid > GAP else "below"
        require(paid == 1024 or paid > GAP)
        out[group+"_pairs"] += 1
        out[group+"_old"] += int(p["workspace"] == "wide")
        out[group+"_gap"] += gap
        out.update(floor=charge_floor(paid), above_floor=gap-charge_floor(paid),
                   changed_route=int(p["workspace"] == "snapshot"),
                   exhausted_saving=int(paid >= GAP))
    return out


def summary(records):
    joint = defaultdict(Counter)
    changed = defaultdict(Counter)
    for f, p in pairs(records):
        group = "stable" if f["world"] == "stable" else "changed_single" if f["openness"] == 1 else "changed_open"
        tab = account(f, p)
        joint[group].update(tab)
        if group == "changed_open":
            changed[f["history"]].update(tab)
    tab = joint["changed_open"]
    require(tab["pairs"] == tab["jointly_exact"] == 3*sum(HISTORIES.values()))
    require(tab["floor"]+tab["above_floor"] == tab["late_gap"])
    require(tab["late_gap"]+tab["skip_gap"]+tab["checked_without_old_charge_gap"] == tab["total_gap"])
    require(all(h["pairs"] == 3 for h in changed.values()))
    totals = [h["total_gap"] for h in changed.values()]
    return dict(histories=len(totals), by_condition=dict(joint),
                changed_open_histories=dict(more=sum(x > 0 for x in totals), equal=totals.count(0),
                                            less=sum(x < 0 for x in totals),
                                            with_late_check=sum(h["late_pairs"] > 0 for h in changed.values()),
                                            leave_one_out_min=sum(totals)-max(totals),
                                            leave_one_out_max=sum(totals)-min(totals)))


if __name__ == "__main__":
    print(json.dumps(summary(json.loads(SOURCE.read_bytes())["records"]), sort_keys=True, indent=2))
