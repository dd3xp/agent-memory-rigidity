"""Trace-level analysis for v13. One bare path per state. No model access."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from pathlib import Path
from statistics import mean

from .analysis import usage_summary
from .post_catalog_analysis import BINARY, METRICS, path_features
from .runner import load, save
from .source_design import ARMS, LEVELS, PHYSICAL, STUDY
from .source_replay import reconstruct
from .source_score import contrast, difference, extract, openness, support, transition

LABELS = ("block", "current", "level", "first_slot", "gate", "matched", "anchor", "prefix_work",
          "baseline_exact", "baseline_work")
EXTRA = ("first_rejection", "direct_repair", "same_method_repair", "position")


def assignments(report, graphs):
    rows = extract(report)
    matched = support(rows)
    cases = {c["folder"]: c for c in graphs["evaluation"]}
    for r, e in zip(rows, report["episodes"], strict=True):
        case = cases[r["folder"]]
        r.update(matched=(r["block"], r["level"]) in matched, anchor=case["anchor"])
        if r["gate"] != "eligible":
            continue
        for pos, a in enumerate(r["permutation"], 1):
            fork = e["continuations"][a]
            r[a].update(path_features(e["prefix"], fork, case))
            cut = fork["second_end"] - len(e["prefix"]["trace"])
            trace = fork["result"]["trace"]
            late = trace[cut:]
            rejected = any(t.get("reason") == "incorrect_release" for t in late)
            direct = r[a]["repaired"] and [t["status"] for t in late] == ["materialized", "published"]
            methods = [t["action"][0] for t in trace if t["status"] == "materialized"]
            same = r[a]["repaired"] and methods[0] == methods[-1]
            r[a].update(position=pos, first_rejection=2 if r[a]["rejected"] else 3 if rejected else None,
                        direct_repair=int(direct), same_method_repair=int(same))
    return sorted(rows, key=lambda r: (r["block"], r["level"], r["current"]))


def totals(rows, arm):
    fields = (*BINARY, "work", "expensive", "anchor_read", "third", "rejected", "repair_available",
              "repaired", "same_method_repair", "direct_repair")
    values = {k: sum(r[arm][k] for r in rows) for k in fields}
    correct = len(rows) - values["wrong"] - values["no_operation"]
    return values | dict(correct=correct, n=len(rows),
                         rejection_only_on_last=sum(r[arm]["first_rejection"] == 3 for r in rows),
                         status=dict(Counter(r[arm]["terminal"] for r in rows)))


def paired(rows, arm):
    """The common bare path is a repeated reference, never an independent second control."""
    shifts, deliveries, immediate = Counter(), Counter(), Counter()
    work = []
    flips = []
    for r in rows:
        x, y = r["bare"], r[arm]
        label = transition(x, y)
        shifts[label] += 1
        deliveries[f'{x["exact"]}{y["exact"]}'] += 1
        immediate[f'{x["immediate"]}{y["immediate"]}'] += 1
        if x["exact"] and y["exact"]:
            work.append(y["work"] - x["work"])
        if label in ("correct_to_wrong", "wrong_to_correct"):
            flips.append(dict(block=r["block"], level=r["level"], direction=label,
                              same_workspace=x["workspace"] is not None and x["workspace"] == y["workspace"],
                              same_operation=x["operation"] is not None and x["operation"] == y["operation"]))
    return dict(n=len(rows), changes=dict(shifts), final=dict(deliveries), immediate=dict(immediate),
                joint_deliveries=len(work), joint_extra_work=sum(work) if work else None,
                costlier=sum(d > 0 for d in work), cheaper=sum(d < 0 for d in work),
                tied=sum(d == 0 for d in work), substitutions=flips)


def describe(rows):
    return dict(n=len(rows), totals={a: totals(rows, a) for a in ARMS},
                versus_bare={a: paired(rows, a) for a in ARMS[1:]})


def changes(pairs):
    """Within-block means over both rules, no additional tests."""
    out = {}
    for k in ("trace", "note"):
        for same in (True, False):
            by_block = {}
            for (b, _), pair in pairs.items():
                by_block.setdefault(b, []).extend(pair.values())
            effects = {}
            for field in (*BINARY, "work"):
                per_block = [mean(difference(r, k, same, field) for r in subset) for subset in by_block.values()]
                effects[field] = mean(per_block) if per_block else None
            out[k + ("_aligned" if same else "_opposite")] = effects
    return out


def analyze(report, graphs, ledger):
    rows = assignments(report, graphs)
    selected = [r for r in rows if r["gate"] == "eligible"]
    matched = support(rows)
    cells = {}
    for c in PHYSICAL:
        group = [r for r in rows if r["current"] == c]
        eligible = [r for r in selected if r["current"] == c]
        cells[c] = dict(gates=dict(Counter(r["gate"] for r in group)), assigned=len(group),
                        bare_delivered=sum(r["baseline_exact"] for r in group),
                        all_eligible=describe(eligible), matched=describe([pair[c] for pair in matched.values()]),
                        raw_by_level={str(l): {a: totals([r for r in eligible if r["level"] == l], a)
                                               for a in ARMS} for l in LEVELS})
    cost = sum(r["baseline_work"] for r in rows)
    additional = {a: sum(r[a]["work"] for r in selected) for a in ARMS[1:]}
    usage, paid = {}, {}
    for a in ("prefix", *ARMS):
        sub = [c for c in ledger if c["arm"] == a]
        usage[a] = usage_summary(sub)
        paid[a] = {"decisions": len(sub), "physical": sum(len(c["physical_attempts"]) for c in sub)}
    return dict(study=STUDY, primary=contrast(rows), openness=openness(rows), cells=cells,
                matched_contrasts=changes(matched), eligible=len(selected), unpaired=len(selected)-2*len(matched),
                bare_delivered=sum(r["baseline_exact"] for r in rows),
                work=dict(bare_paths=cost, additional=additional, total=cost+sum(additional.values())),
                calls=report["decision_calls"], physical=report["physical_model_requests"],
                usage=report["usage"], usage_by_arm=usage, call_counts=paid), rows


def export(source, destination):
    report, graphs = load(source/"result.json"), load(source/"graphs.json")
    ledger = load(source/"model-decisions.json")
    reconstruct(report, graphs, load(source/"cross-plan.json"), ledger)
    summary, rows = analyze(report, graphs, ledger)
    destination.mkdir(parents=True, exist_ok=False)
    save(destination/"summary.json", summary)
    save(destination/"assignments.json", rows)
    metrics = (*METRICS, *EXTRA)
    with (destination/"assignments.csv").open("x", encoding="utf8", newline="") as f:
        writer = DictWriter(f, [*LABELS, *(f"{a}_{m}" for a in ARMS for m in metrics)], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in LABELS}
                            | {f"{a}_{m}": r[a][m] for a in ARMS if a in r for m in metrics})
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = export(args.source, args.destination)
    print({k: result["primary"][k] for k in ("blocks", "pairs", "effect")})
