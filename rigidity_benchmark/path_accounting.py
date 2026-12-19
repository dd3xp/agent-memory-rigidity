"""Decompose paired work from public physical traces, including unsuccessful attempts.

The successful-path identity is catalog + optimal work + first-edge loss + later excess.
When only one arm succeeds this is no longer a common completion baseline. Retain both
actual bills separately. No inference about what the reader believed is required.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from research.build_reuse import digest
from .runner import load, save
from .semantic_design import CATALOG_FEE, OPERATION_FEE
from .strategy_lab import MINIMUM

V8, V9 = "release-v8-competitive", "release-v9-repetition"
ARMS = ("facts", "procedure")
OUTCOMES = ("both", "gained", "lost", "neither")
MATCHED_STATE = ("actions_remaining", "candidate", "catalog_known", "coverage", "minimum",
                 "paid_artifact_and_operation", "trace_position", "turn", "workspace")


def costs(episode):
    result = episode["result"]
    trace = result["trace"]
    paid = [(i, e) for i, e in enumerate(trace) if e["status"] == "read"]
    catalog = sum(e["status"] == "catalog_inspected" for e in trace) * CATALOG_FEE
    artifacts = sum(e["charged_bytes"] for _, e in paid)
    ops = sum(e["status"] == "materialized" for e in trace) * OPERATION_FEE
    total = catalog + artifacts + ops
    if (catalog, artifacts, ops, total) != tuple(result[k] for k in (
            "catalog_bytes", "artifact_bytes", "operation_work", "charged_work")):
        raise ValueError("Actual bill differs from executed work")
    out = {"total": total, "catalog": catalog, "exact": result["exact"]}
    if not out["exact"]:
        return out
    if not paid:
        raise ValueError("No first edge on successful route")
    index, event = paid[0]
    charge = event["charged_bytes"]
    # With two identical shard prices, the suffix is cheaper than restarting.
    first = 2*charge + OPERATION_FEE - MINIMUM
    later = total - catalog - MINIMUM - first
    if first not in (0, 3072) or later < 0:
        raise ValueError("Inconsistent attainable work")
    states = episode["states"]
    # Strict subset: inspected at decision one, next decision begins with the first read.
    ready = None
    if index == 1 and trace[0]["status"] == "catalog_inspected" and len(states) >= 2:
        state = states[1]
        if (state["turn"] == 2 and state["trace_position"] == 1 and state["catalog_known"]
                and state["minimum"] and state["minimum"]["additional_work"] == MINIMUM):
            ready = {k: state[k] for k in MATCHED_STATE}
    return out | {"first": first, "later": later, "ready": ready, "slot": event["action"][1].split("/")[0]}


def partition(facts, procedure):
    if facts["arm"] != "facts" or procedure["arm"] != "procedure" or any(facts[k] != procedure[k] for k in (
            "catalog_sha256", "historical_facts_sha256", "anchor", "reader_model", "layout",
            "world", "level", "panel", "cohort", "probe")):
        raise ValueError("Different conditions within a pair")
    f, p = costs(facts), costs(procedure)
    outcome = {(True, True): "both", (False, True): "gained", (True, False): "lost",
               (False, False): "neither"}[f["exact"], p["exact"]]
    row = {"outcome": outcome, "facts_work": f["total"], "procedure_work": p["total"],
           "delta": p["total"] - f["total"], "facts_slot": facts["first_slot"],
           "procedure_slot": procedure["first_slot"]}
    if outcome == "both":
        same = f["ready"] is not None and f["ready"] == p["ready"]
        row.update({k: p[k]-f[k] for k in ("catalog", "first", "later")})
        row.update(same_start=same, facts_entry=f["slot"], procedure_entry=p["slot"])
        if row["catalog"] + row["first"] + row["later"] != row["delta"]:
            raise ValueError("Double counted an edge")
    return row


def summarize(rows):
    partitioned = {}
    for label in OUTCOMES:
        selected = [r for r in rows if r["outcome"] == label]
        partitioned[label] = {"n": len(selected), **{k: sum(r[k] for r in selected)
                              for k in ("facts_work", "procedure_work", "delta")}}
    total = sum(r["delta"] for r in rows)
    if total != sum(r["delta"] for r in partitioned.values()):
        raise ValueError("Unaccounted cost")
    joint = [r for r in rows if r["outcome"] == "both"]
    for label, entries in (("components", joint), ("same_start", [r for r in joint if r["same_start"]])):
        moves = Counter((r["first"] > 0) - (r["first"] < 0) for r in entries)
        partitioned["both"][label] = {
            "n": len(entries), "first_costlier": moves[1], "first_equal": moves[0], "first_cheaper": moves[-1],
            **{k: sum(r[k] for r in entries) for k in ("catalog", "first", "later", "delta")},
        }
    return {"n": len(rows), "all_work_delta": total, "outcomes": partitioned}


def read_pairs(source):
    receipt = load(source / "verification.json")
    if receipt["status"] != "passed":
        raise ValueError("Requires verified data")
    for name in ("result.json", "graphs.json"):
        if digest((source/name).read_bytes()) != receipt["public_projection_and_analysis"][name]["sha256"]:
            raise ValueError("Projection mismatch")
    report = load(source / "result.json")
    graphs = load(source / "graphs.json")
    study = report["study"]
    if study not in (V8, V9) or graphs["study"] != study:
        raise ValueError("Unsupported release")
    cohorts = range(1, (8 if study == V8 else 16)+1)
    allocations = {}
    for case in graphs["evaluation"]:
        c = case["cohort"]
        group = case.get("sequence", "v8"), case.get("block", c)
        if allocations.setdefault(c, group) != group:
            raise ValueError("Conflicting group allocation")
    expected = set(product(cohorts, ("stable", "changed"), (("fixed", n) for n in (1,2,3,4)), ARMS))
    expected.update(product(cohorts, ("stable", "changed"), (("swap", n) for n in (1,2,3)), ARMS))
    pairs = defaultdict(dict)
    for e in report["episodes"]:
        if e["reader_kind"] != "origin" or e["probe"] != "natural":
            continue
        key = e["cohort"], e["world"], (e["panel"], e["level"]), e["arm"]
        if key not in expected:
            raise ValueError("Unexpected or repeated cell")
        expected.remove(key)
        pairs[key[:-1]][e["arm"]] = e
    if expected:
        raise ValueError("Missing assignment")
    rows = []
    for (c, world, (panel, level)), episodes in sorted(pairs.items()):
        group, block = allocations[c]
        rows.append({"group": group, "block": block, "cohort": c, "world": world, "panel": panel,
                     "level": level} | partition(**episodes))
    return rows


def analyze(source):
    rows = read_pairs(source)
    groups = {}
    for g in sorted({r["group"] for r in rows}):
        subset = [r for r in rows if r["group"] == g]
        if len(subset) != 112 or {r["block"] for r in subset} != set(range(1, 9)):
            raise ValueError("Unbalanced history set")
        groups[g] = {"all": summarize(subset)}
        for price in ("fixed", "swap"):
            prices = [r for r in subset if r["panel"] == price]
            groups[g][price] = summarize(prices)
            for w in ("stable", "changed"):
                groups[g][price+"/"+w] = summarize([r for r in prices if r["world"] == w])
    return {"scope": "Exploratory origin reader, natural trials only. Positive cost = more work with note.",
            "groups": groups, "pairs": rows}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, analyze(args.source))
