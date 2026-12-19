"""Matched randomization contrasts for own-workflow reuse under rotated price histories."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import mean

from research.build_reuse import digest
from .cross_analysis import write_csv
from .repetition_design import ARMS, BLOCKS, MENUS, WORLDS, assignments
from .repetition_scoring import reconstruct
from .runner import load, save

SEQUENCES = ("repeat", "rotate")
PANELS = ("fixed", "swap")
SHARED = tuple(n for p, n in MENUS if p == "swap")
CELLS = tuple(product(WORLDS, SHARED))
ENDPOINT = "informed_anchor"
COUNTS = (
    "exact", "exposed", "catalog_inspected", "no_read", "blind_read", "informed_read",
    "informed_anchor", "informed_twin", "informed_historical_method", "costly_anchor",
    "costly_alias", "informed_costly", "assigned_informed_loss", "processed",
    "informed_processing", "informed_wrong", "any_informed_wrong", "repair_possible",
    "corrected_order", "recovered_after_informed_error", "invalid_tool", "submitted", "charged_work",
    "failed_work", "catalog_bytes", "artifact_bytes", "operation_work", "decisions", "physical",
)


def enrich(row):
    """Zero-code unobserved *events* for assignment counts. Missing conditional losses stay null."""
    informed = row["informed_read"]
    loss = row["informed_loss"]
    error = row["any_informed_wrong"]
    if informed != (loss is not None) or (informed and loss not in (0, 3072)):
        raise ValueError("Unexpected cost opportunity")
    if row["charged_work"] != sum(row[k] for k in ("artifact_bytes", "catalog_bytes", "operation_work")):
        raise ValueError("Work decomposition changed")
    return row | {
        "no_read": not row["read"], "informed_twin": informed and row["first_slot_name"] == row["other"],
        "informed_costly": bool(loss), "assigned_informed_loss": loss if informed else 0,
        "failed_work": 0 if row["exact"] else row["charged_work"],
        "repair_possible": error and row["informed_error_exit"] in ("feasible", "same_batch"),
        "recovered_after_informed_error": error and row["recovered"],
    }


def match(rows):
    design = {a["cohort"]: a for a in assignments()}
    expected = {(h, w, p, n, a) for h, w, (p, n), a in product(design, WORLDS, MENUS, ARMS)}
    table = {}
    for r in rows:
        key = tuple(r[k] for k in ("cohort", "world", "panel", "level", "arm"))
        if key not in expected:
            raise ValueError("Missing match, duplicate, or unregistered arm")
        expected.remove(key)
        if any(r[k] != design[r["cohort"]][k] for k in ("block", "sequence", "anchor", "other")):
            raise ValueError("Block allocation changed")
        table[key] = r
    if expected:
        raise ValueError("Incomplete assignment denominator")
    pairs = []
    for h, w, (p, n) in product(design, WORLDS, MENUS):
        f, t = (table[h, w, p, n, a] for a in ARMS)
        if f["exposed"] or f["twice_a"] != t["twice_a"]:
            raise ValueError("Unmatched old history or invalid exposure")
        joint = f["exact"] and t["exact"]
        observed = f["informed_read"] and t["informed_read"]
        pairs.append({k: f[k] for k in ("block", "cohort", "sequence", "anchor", "other",
                                        "world", "panel", "level", "twice_a")} | {
            "facts_slot": f["first_slot"], "procedure_slot": t["first_slot"],
            "both_exact": joint, "both_informed": observed,
            "both_ops": f["informed_processing"] and t["informed_processing"],
            "joint_work_delta": t["charged_work"] - f["charged_work"] if joint else None,
            "joint_excess_delta": (t["success_excess_ex_catalog"] - f["success_excess_ex_catalog"]
                                   if joint else None),
            "observed_loss_delta": t["informed_loss"] - f["informed_loss"] if observed else None,
        } | {k: t[k] - f[k] for k in COUNTS})
    return pairs


def randomization_test(numerators):
    """Exact sharp-null sign reference. The unit is a randomized block, not a decision."""
    if len(numerators) != BLOCKS or any(type(v) is not int for v in numerators):
        raise ValueError("Need eight integer block contrasts")
    observed = sum(numerators)
    totals = Counter(sum(x * s for x, s in zip(numerators, signs))
                     for signs in product((-1, 1), repeat=BLOCKS))
    tail = sum(n for value, n in totals.items() if abs(value) >= abs(observed))
    return {"observed_numerator": observed, "extreme_or_tied": tail, "permutations": 2**BLOCKS,
            "two_sided": tail / 2**BLOCKS, "distribution": [[k, v] for k, v in sorted(totals.items())]}


def maybe_mean(values):
    available = [v for v in values if v is not None]
    return mean(available) if available else None


def primary(pairs):
    """Each complete eight-arm set contributes one price-by-history contrast."""
    table = {(p["block"], p["world"], p["level"], p["sequence"], p["panel"]): p for p in pairs}
    if len(table) != len(pairs) or len(pairs) != BLOCKS * 2 * len(WORLDS) * len(MENUS):
        raise ValueError("Mismatched pair count")
    blocks = []
    for b in range(1, BLOCKS + 1):
        panel_counts = Counter()
        complete = []
        for w, n in CELLS:
            group = {(s, p): table[b, w, n, s, p] for s, p in product(SEQUENCES, PANELS)}
            for (s, p), row in group.items():
                panel_counts[s + "_" + p] += row[ENDPOINT]
            if all(row["both_informed"] for row in group.values()):
                complete.append(sum((1 if s == "repeat" else -1) * (1 if p == "swap" else -1) * row[ENDPOINT]
                                    for (s, p), row in group.items()))
        fixed = panel_counts["repeat_fixed"] - panel_counts["rotate_fixed"]
        swap = panel_counts["repeat_swap"] - panel_counts["rotate_swap"]
        blocks.append({"block": b, **panel_counts, "fixed": fixed, "swap": swap, "numerator": swap-fixed,
                       "contrast": (swap-fixed) / len(CELLS), "complete_octets": len(complete),
                       "complete_numerator": sum(complete), "complete_contrast": maybe_mean(complete)})
    nums = [b["numerator"] for b in blocks]
    loo = [(sum(nums) - x) / ((BLOCKS-1) * len(CELLS)) for x in nums]
    joint = sum(b["complete_octets"] for b in blocks)
    components = {k: sum(b[k] for b in blocks)
                  for k in ("repeat_fixed", "repeat_swap", "rotate_fixed", "rotate_swap", "fixed", "swap")}
    return {"blocks": blocks, "denominator": BLOCKS * len(CELLS), "component_numerators": components,
            "contrast": sum(nums) / (BLOCKS * len(CELLS)), "signs": {
                "positive": sum(x > 0 for x in nums), "zero": nums.count(0), "negative": sum(x < 0 for x in nums)},
            "leave_one_out": loo, "range": [min(loo), max(loo)], "sharp_null": randomization_test(nums),
            "positive_swap_component": components["swap"] > 0,
            "complete_octets": joint, "complete_octet_average": (
                sum(b["complete_numerator"] for b in blocks) / joint if joint else None),
            "complete_block_average": maybe_mean(b["complete_contrast"] for b in blocks)}


def select(rows, **conditions):
    return [r for r in rows if all(r[k] == v for k, v in conditions.items())]


def describe(rows, pairs):
    arms = {}
    for arm in ARMS:
        data = select(rows, arm=arm)
        if len(data) != len(pairs):
            raise ValueError("Asymmetric denominator")
        arms[arm] = {"assigned": len(data), **{k: sum(r[k] for r in data) for k in COUNTS},
                     "error_exit": dict(Counter(r["informed_error_exit"] for r in data if r["any_informed_wrong"]))}
    return {"arms": arms, "pairs": len(pairs), "delta_sums": {k: sum(p[k] for p in pairs) for k in COUNTS},
            "both_read_informed": sum(p["both_informed"] for p in pairs),
            "both_ops_informed": sum(p["both_ops"] for p in pairs),
            "joint_success": sum(p["both_exact"] for p in pairs),
            "mean_joint_work_delta": maybe_mean(p["joint_work_delta"] for p in pairs),
            "mean_joint_excess_delta": maybe_mean(p["joint_excess_delta"] for p in pairs),
            "mean_both_informed_loss_delta": maybe_mean(p["observed_loss_delta"] for p in pairs),
            "mean_both_informed_order_delta": maybe_mean(p["informed_wrong"] for p in pairs if p["both_ops"])}


def manipulation(histories):
    out = {}
    for s in SEQUENCES:
        data = select(histories, sequence=s)
        if len(data) != BLOCKS or {h["block"] for h in data} != set(range(1, BLOCKS+1)):
            raise ValueError("Incomplete old history allocation")
        out[s] = {"histories": len(data), **{k: sum(h[k] for h in data) for k in (
            "exact_1", "exact_2", "note_accepted", "exact_a_1", "exact_a_2", "twice_a",
        )}}
        for i in (1, 2):
            for label in ("anchor", "other"):
                out[s][f"first_paid_{label}_{i}"] = sum(h[f"first_paid_{i}"] == h[label] for h in data)
    out["twice_difference"] = out["repeat"]["twice_a"] - out["rotate"]["twice_a"]
    return out


def summarize(rows, histories):
    rows = [enrich(r) for r in rows]
    pairs = match(rows)

    def group(**filters):
        return describe(select(rows, **filters), select(pairs, **filters))

    cells = {f"{s}/{w}/{p}/{n}": group(sequence=s, world=w, panel=p, level=n)
             for s, w, (p, n) in product(SEQUENCES, WORLDS, MENUS)}
    prices = {f"{s}/{p}": group(sequence=s, panel=p) for s, p in product(SEQUENCES, PANELS)}
    matched = {f"{s}/{p}": describe(
        [r for r in select(rows, sequence=s, panel=p) if r["level"] in SHARED],
        [r for r in select(pairs, sequence=s, panel=p) if r["level"] in SHARED],
    ) for s, p in product(SEQUENCES, PANELS)}
    return {"primary": primary(pairs), "learning": manipulation(histories), "cells": cells,
            "by_price_overlap": matched, "by_price_all_levels": prices, "all": group()}, rows, pairs


def export(source, output):
    report = load(source / "result.json")
    ledger = load(source / "model-decisions.json")
    rows, histories = reconstruct(report, load(source / "cross-plan.json"), load(source / "graphs.json"), ledger)
    summary, episodes, pairs = summarize(rows, histories)
    summary.update(study=report["study"], mode=report["mode"], usage=report["usage"],
                   usage_by_phase=report["usage_by_phase"],
                   hashes={n: digest((source / n).read_bytes()) for n in (
                       "cross-plan.json", "graphs.json", "result.json", "model-decisions.json")})
    output.mkdir(parents=True, exist_ok=False)
    for name, data in (("episodes", episodes), ("pairs", pairs), ("histories", histories),
                       ("blocks", summary["primary"]["blocks"])):
        write_csv(output / (name+".csv"), data)
    save(output / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    export(args.source, args.output)
