"""History-weighted decisions on committed branches, preserving zero-opportunity histories."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from pathlib import Path
from statistics import mean

from .repair import baseline
from .repair_design import COHORTS, LEVELS, WORLDS
from .runner import load, save

ARMS = ("facts", "procedure")
METRICS = ("repeat", "switch_repeat", "method_change_repeat", "switch", "correct",
           "no_operation", "exact", "in_place_exact", "cheapest_exact", "extra_work",
           "invalid_response", "rejected", "operation_count", "read_bytes")


def classify(prefix, suffix):
    old, = (e for e in prefix["trace"] if e["status"] == "materialized")
    ops = [e for e in suffix["trace"] if e["status"] == "materialized"]
    first = ops[0] if ops else None
    repeat = bool(first and first["action"][1] == old["action"][1])
    switched = bool(first and first["state"]["workspace"] != old["state"]["workspace"])
    method_change = bool(first and first["action"][0] != old["action"][0])
    correct = bool(first and not repeat)
    return {"repeat": int(repeat), "switch_repeat": int(switched and repeat),
            "method_change_repeat": int(method_change and repeat), "switch": int(switched),
            "correct": int(correct), "no_operation": int(not first), "exact": int(suffix["exact"]),
            "in_place_exact": int(correct and not switched and suffix["exact"]),
            "cheapest_exact": int(suffix["exact"] and suffix["additional_work"] == 256),
            "extra_work": suffix["additional_work"], "invalid_response": int(suffix["status"] == "invalid_response"),
            "rejected": int(any(e["status"] == "rejected" for e in suffix["trace"])),
            "operation_count": len(ops),
            "read_bytes": sum(e["charged_bytes"] for e in suffix["trace"] if e["status"] == "read"),
            "first_workspace": first["state"]["workspace"] if first else None,
            "first_method": first["action"][0] if first else None,
            "first_order": first["action"][1] if first else None}


def randomization(differences):
    """Integer weights 12/n_h preserve the mean of history means. Include both tails and ties."""
    if not differences:
        return None
    weights = [d * (12 // len(group)) for group in differences for d in group if d]
    counts = Counter({0: 1})
    for w in weights:
        updated = Counter()
        for v, freq in counts.items():
            updated[v-w] += freq
            updated[v+w] += freq
        counts = updated
    obs = sum(weights)
    total = sum(counts.values())
    extreme = sum(n for v, n in counts.items() if abs(v) >= abs(obs))
    return {"nonzero_pairs": len(weights), "integer_numerator": obs, "permutations": total,
            "extreme": extreme, "p_two_sided": extreme / total}


def endpoint(pairs, field):
    histories = []
    groups = []
    for h in range(1, COHORTS + 1):
        rows = [r for r in pairs if r["cohort"] == h]
        diffs = [r["procedure"][field] - r["facts"][field] for r in rows]
        if diffs:
            groups.append(diffs)
        histories.append({"cohort": h, "pairs": len(rows), "net": sum(diffs),
                          "mean": mean(diffs) if diffs else None})
    means = list(map(mean, groups))
    omit = [mean(means[:i]+means[i+1:]) for i in range(len(means))] if len(means) > 1 else []
    output = {"by_history": histories, "histories": len(means), "pairs": len(pairs),
              "history_mean": mean(means) if means else None,
              "pair_mean": mean(d for g in groups for d in g) if groups else None,
              "positive_zero_negative": [sum(x > 0 for x in means), means.count(0), sum(x < 0 for x in means)],
              "leave_one_history_out": [min(omit), max(omit)] if omit else None}
    if field == "repeat":
        output["randomization"] = randomization(groups)
    return output

def aggregate(rows):
    pairs = [r for r in rows if r["gate"] == "eligible"]
    totals = {a: {m: sum(r[a][m] for r in pairs) for m in METRICS} for a in ARMS}
    return {"assigned": len(rows), "eligible": len(pairs), "gates": dict(Counter(r["gate"] for r in rows)),
            "baseline_exact": sum(r["baseline_exact"] for r in rows),
            "procedure_first": sum(r["note_first"] for r in pairs),
            "available_notes": sum(r["memory_available"] for r in pairs),
            "totals": totals,
            "net": {m: totals["procedure"][m]-totals["facts"][m] for m in METRICS},
            "cross_tabs": {m: dict(Counter(f'{p["facts"][m]}{p["procedure"][m]}' for p in pairs))
                           for m in ("repeat", "switch_repeat", "exact", "no_operation", "cheapest_exact")}}


def analyze(report):
    rows = []
    for e in report["episodes"]:
        r = {k: e[k] for k in ("cohort", "world", "level", "first_slot", "memory_available", "note_first")}
        r.update(gate=e["gate"]["gate"], baseline_exact=baseline(e)["exact"],
                 baseline_work=baseline(e)["charged_work"], prefix_work=e["prefix"]["charged_work"],
                 prefix_workspace=e["prefix"]["workspace"])
        if r["gate"] == "eligible":
            for arm in ARMS:
                r[arm] = classify(e["prefix"], e["continuations"][arm]["result"])
        rows.append(r)
    rows.sort(key=lambda r: (r["cohort"], r["world"], r["level"]))
    eligible = [r for r in rows if r["gate"] == "eligible"]
    changed = [r for r in eligible if r["world"] == "changed"]
    primary = endpoint(changed, "repeat")
    worlds = {}
    for world in WORLDS:
        tasks = [r for r in rows if r["world"] == world]
        pairs = [r for r in tasks if r["gate"] == "eligible"]
        worlds[world] = aggregate(tasks) | {
            "levels": {str(n): aggregate([r for r in tasks if r["level"] == n]) for n in LEVELS},
            "history_gates": [dict(Counter(r["gate"] for r in tasks if r["cohort"] == h))
                              for h in range(1, COHORTS+1)],
            "first_call": {a: aggregate([r for r in pairs if r["note_first"] == (a == "procedure")])
                           for a in ARMS},
            "history_endpoints": {m: endpoint(pairs, m) for m in ("repeat", "switch_repeat", "exact", "extra_work")},
        }
    histories = report["histories"]
    old = [t for h in histories for t in h["old_tasks"]]
    costs = {"old": sum(t["charged_work"] for t in old),
             "shared_prefixes": sum(r["prefix_work"] for r in rows),
             "single_continuations": sum(r["baseline_work"]-r["prefix_work"] for r in rows if "facts" not in r),
             "paired_facts": sum(r["facts"]["extra_work"] for r in eligible),
             "paired_procedure": sum(r["procedure"]["extra_work"] for r in eligible)}
    costs["total"] = sum(costs.values())
    if costs["total"] != costs["old"] + sum(r["baseline_work"] for r in rows) + costs["paired_procedure"]:
        raise ValueError("Duplicated prefix or missing expenditure")
    return {"study": report["study"], "mode": report["mode"], "primary": primary, "worlds": worlds,
            "accepted_notes": sum(h["write"]["accepted"] for h in histories), "learning_exact": sum(t["exact"] for t in old),
            "work": costs, "calls": report["decision_calls"], "physical": report["physical_model_requests"],
            "usage": report["usage"]}, rows


def export(source, destination):
    from .repair_scoring import reconstruct
    report, ledger = load(source/"result.json"), load(source/"model-decisions.json")
    reconstruct(report, load(source/"graphs.json"), load(source/"cross-plan.json"), ledger)
    summary, rows = analyze(report)
    dest = Path(destination)
    dest.mkdir(parents=True, exist_ok=False)
    save(dest/"summary.json", summary)
    save(dest/"assignments.json", rows)
    with (dest/"assignments.csv").open("x", encoding="utf8", newline="") as f:
        keys = ("cohort", "world", "level", "first_slot", "gate", "note_first", "memory_available",
                "baseline_exact", "prefix_workspace", "prefix_work", "baseline_work")
        fields = (*METRICS, "first_workspace", "first_method", "first_order")
        writer = DictWriter(f, [*keys, *(f"{a}_{m}" for a in ARMS for m in fields)], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in keys} | {f"{a}_{m}": r[a][m] for a in ARMS if a in r for m in fields})
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = export(args.source, args.destination)
    print({k: v for k, v in result["primary"].items() if k != "by_history"})
