"""Compare optional-inspection series without counting reused learning histories twice."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from statistics import mean

from research.build_reuse import canonical, digest

from .environment import ARMS, LEGACY, NEW, OPENNESS, WORLD_STATES
from .remaining_analysis import export_csv, observed
from .replication_analysis import behavior, effect
from .runner import load, save

SOURCES = (
    ("initial", "rigidity-release-v2-optional-catalog-20261209"),
    ("replication", "rigidity-release-v2-replication-20261209"),
    ("price", "rigidity-commitment-cost-iteration-20261209"),
    ("fresh", "rigidity-remaining-cost-20261212"),
)
DRAWS_SEED = 2026121239


def verified(folder):
    receipt = load(folder / "verification.json")
    for name, key in (("report.json", "report_sha256"), ("public-result.json", "public_result_sha256")):
        if digest((folder / name).read_bytes()) != receipt[key]:
            raise ValueError("The archived report changed")
    if receipt["status"] != "verified" or receipt["new_model_calls_for_replay"] != 0:
        raise ValueError("Use only original verified experiments")
    return load(folder / "report.json"), receipt["public_result_sha256"]


def build_source(runs):
    """Reduce private receipts to history hashes, observable actions and byte totals."""
    data, records, hashes = {}, [], {}
    prior, hashes["catalog_provided"] = verified(runs / "rigidity-release-v1-20261209")
    for name, directory in SOURCES:
        folder = runs / directory
        report, hashes[name] = verified(folder)
        if name == "price":
            bundle = load(folder / "suite/source-bundle.json")
            if (report["prior_result_sha256"] != hashes["replication"] or
                    bundle["previous_result_sha256"] != hashes["replication"]):
                raise ValueError("Incorrect reuse lineage")
            history = {h["cohort"]: (digest(canonical(h["facts"])), digest(canonical(h["memory"])))
                       for h in bundle["histories"]}
            if any(data["replication"][c] != h for c, h in history.items()):
                raise ValueError("A reused history is different from the replication checkpoint")
        else:
            history = {h["cohort"]: (h["facts_sha256"], h["memory_sha256"]) for h in report["source_checkpoints"]}
        data[name] = history
        if name == "initial":
            old = {h["cohort"]: h["frozen_memory_sha256"] for h in prior["training"]}
            if any(history[row["cohort"]] != (row["historical_facts_sha256"], old[row["cohort"]])
                   for row in prior["rows"]):
                raise ValueError("The mandatory and optional catalog studies have different sources")
        for row in report["rows"]:
            if row.get("phase", "principal") != "principal":
                continue
            result = row["result"]
            timing = behavior(row)
            facts, note = history[row["cohort"]]
            if row.get("historical_facts_sha256", facts) != facts:
                raise ValueError("The factual history changed")
            records.append({
                "sample": name, "history": facts, "note_hash": note,
                "price": row.get("price", "low_upfront" if name == "fresh" else "original"),
                **{key: row[key] for key in ("cohort", "arm", "memory_exposed", "world", "openness",
                                            "catalog_sha256", "layout")},
                **{key: result[key] for key in ("exact", "workspace", "status", "catalog_bytes", "artifact_bytes",
                                                "total_read_bytes", "minimum_artifact_bytes")},
                **timing,
            })
    return {
        "public_result_sha256": hashes, "catalog_provided": {
            "shared_with": "initial", "tasks": len(prior["rows"]),
            "exact_at_minimum": sum(r["result"]["exact"] and r["result"]["excess_artifact_bytes"] == 0
                                    for r in prior["rows"])},
        "records": records,
    }


def pairs(rows):
    index = defaultdict(dict)
    for row in rows:
        key = row["history"], row["world"], row["openness"]
        if row["arm"] in index[key]:
            raise ValueError("A history is represented twice at one level")
        index[key][row["arm"]] = row
    expected = set(product({r["history"] for r in rows}, WORLD_STATES, OPENNESS))
    if set(index) != expected or any(set(group) != set(ARMS) for group in index.values()):
        raise ValueError("Missing paired conditions")
    result = []
    for (history, world, level), pair in sorted(index.items()):
        a, b = (pair[arm] for arm in ARMS)
        if any(a[key] != b[key] for key in ("catalog_sha256", "layout", "note_hash", "price",
                                            "minimum_artifact_bytes", "sample", "cohort")):
            raise ValueError("The two arms have different controls")
        for item in (a, b):
            if (item["catalog_bytes"] != 768 * item["catalog_inspected"]
                    or item["artifact_bytes"] + item["catalog_bytes"] != item["total_read_bytes"]
                    or item["late_inspection"] != (item["precommitment"] and item["catalog_inspected"])):
                raise ValueError("Physical cost or timing is inconsistent")
        both = observed(a) and observed(b)
        exact = both and a["exact"] and b["exact"]
        result.append({
            "history": history, "sample": a["sample"], "cohort": a["cohort"], "price": a["price"],
            "world": world, "openness": level, "observed": both, "exact": exact,
            **{k: int(b[k]) - int(a[k]) if both else None for k in ("precommitment", "late_inspection")},
            **{k: b[k] - a[k] if exact else None for k in ("artifact_bytes", "catalog_bytes", "total_read_bytes")},
        })
    return result


def mean_or_none(values):
    return mean(values) if values else None


def summarize(rows):
    grid = pairs(rows)
    histories = sorted({row["history"] for row in rows})
    by_arm = {}
    for arm in ARMS:
        assigned = [r for r in rows if r["arm"] == arm]
        group = [r for r in assigned if observed(r)]
        opened = [r for r in group if r["world"] == "changed" and r["openness"] > 1]
        paid = [r for r in group if r["precommitment"]]
        by_arm[arm] = {
            "assigned": len(assigned), "observed": len(group), "exact": sum(r["exact"] for r in group),
            "early": len(paid), "late_inspection": sum(r["late_inspection"] for r in paid),
            "never_inspected_after_payment": sum(not r["catalog_inspected"] for r in paid),
            "histories_paying_early": len({r["history"] for r in paid}),
            "changed_open_observed": len(opened), "changed_open_exact": sum(r["exact"] for r in opened),
            "changed_open_legacy": sum(r["workspace"] == LEGACY for r in opened),
            "changed_open_snapshot": sum(r["workspace"] == NEW for r in opened),
            "failed_read_charges": sum(r["total_read_bytes"] for r in assigned if not r["exact"]),
        }
    differences = {}
    for measure in ("precommitment", "late_inspection"):
        samples = [[p[measure] for p in grid if p["history"] == h and p["observed"]] for h in histories]
        differences[measure] = effect([mean(sample) for sample in samples if sample], DRAWS_SEED)
    levels = []
    for world, openness in product(WORLD_STATES, OPENNESS):
        cells = [p["total_read_bytes"] for p in grid if p["exact"] and
                 (p["world"], p["openness"]) == (world, openness)]
        levels.append({"world": world, "openness": openness, "exact_pairs": len(cells),
                       "workflow_minus_facts": mean_or_none(cells), "raw_differences": cells})
    common = {}
    for world in WORLD_STATES:
        eligible = {h: {p["openness"]: p["total_read_bytes"] for p in grid if p["history"] == h and
                        p["world"] == world and p["openness"] > 1 and p["exact"]} for h in histories}
        samples = [v for v in eligible.values() if len(v) == 3]
        common[world] = {
            "histories": len(samples), "means_2_4_8": [mean_or_none([v[n] for v in samples]) for n in OPENNESS[1:]],
            "change_2_to_8": effect([v[8] - v[2] for v in samples], DRAWS_SEED),
            "strictly_increasing_histories": sum(v[2] < v[4] < v[8] for v in samples),
        }
    costs = [p for p in grid if p["exact"]]
    return {
        "histories": len(histories), "arms": by_arm, "timing_effects": differences, "cells": levels,
        "common_open_samples": common, "exact_pairs": len(costs), "assigned_pairs": len(grid),
        "observed_pairs": sum(p["observed"] for p in grid),
        "savings": sum(p["total_read_bytes"] < 0 for p in costs),
        "extra": sum(p["total_read_bytes"] > 0 for p in costs),
        "ties": sum(p["total_read_bytes"] == 0 for p in costs),
        "paired_charge_difference": {k: sum(p[k] for p in costs)
                                     for k in ("artifact_bytes", "catalog_bytes", "total_read_bytes")},
    }


def synthesize(source):
    rows = source["records"]
    distinct = [row for row in rows if row["sample"] != "price"]
    counts = Counter(row["sample"] for row in rows)
    if counts != {"initial": 64, "replication": 128, "fresh": 128, "price": 128}:
        raise ValueError("The four optional inspection studies are not complete")
    originals = {r["history"]: r["note_hash"] for r in distinct if r["sample"] == "replication"}
    reused = {r["history"]: r["note_hash"] for r in rows if r["sample"] == "price"}
    if len(reused) != 4 or not reused.items() <= originals.items():
        raise ValueError("The price follow-up must be a subset of the replication histories")
    groups = {name: [r for r in rows if r["sample"] == name] for name in ("initial", "replication", "fresh")}
    groups.update({"repeat_" + price: [r for r in rows if r["sample"] == "price" and r["price"] == price]
                   for price in ("original", "low_upfront")})
    return {
        "public_result_sha256": source["public_result_sha256"], "catalog_provided": source["catalog_provided"],
        "unit": "Independent factual history and learned checkpoint. One optional-catalog grid per new history.",
        "scope": "Descriptive only. Different first prices and layouts. Reused price trials and forced continuations excluded from the combined sample.",
        "timing": "Any charged old artifact before the first inspection, including trials with no inspection. Late inspection requires an actual later catalog receipt.",
        "interval": "Percentile bootstrap of paired history means, 20000 draws with seed 2026121239.",
        "combined_once": summarize(distinct), "separate": {name: summarize(data) for name, data in groups.items()},
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--verified-runs", type=Path, help="Directory holding original receipt-verified private reports.")
    options.add_argument("--source", type=Path, help="Public inspection-series-source.json file.")
    args = parser.parse_args()
    source = load(args.source) if args.source else build_source(args.verified_runs)
    summary = synthesize(source)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / "inspection-series-source.json", source)
    save(args.output / "inspection-series.json", summary)
    export_csv(args.output / "inspection-pairs.csv", pairs([r for r in source["records"] if r["sample"] != "price"]))


if __name__ == "__main__":
    main()
