"""Score the public v11 traces offline. Keep observations, eligibility and costs separate."""
from argparse import ArgumentParser
from collections import Counter
from csv import DictWriter
from pathlib import Path

from .competitive_design import identity
from .post_catalog_design import LEVELS, WORLDS
from .post_catalog_replay import reconstruct
from .post_catalog_score import ARMS, contrast, extract
from .runner import load, save
from .strategy_lab import MINIMUM, offers

CLASSES = ("no_operation", "correct_published", "correct_unfinished", "wrong_published", "wrong_unfinished")
BINARY = ("immediate", "wrong", "no_operation", "exact")
KEYS = ("cohort", "level", "world", "first_slot", "gate", "matched", "note_first", "note_available",
        "anchor", "old_exact", "old_anchor_success", "prefix_work", "baseline_exact", "baseline_work")
METRICS = ("class", *BINARY, "work", "workspace", "method", "price", "anchor_read", "expensive",
           "operation", "order", "turn_two", "rejected", "repair_available", "repaired", "third", "terminal")


def path_features(prefix, branch, case):
    """Measure route by the first paid workspace. Processing is a separate, later choice."""
    result = branch["result"]
    cut = branch["second_end"] - len(prefix["trace"])
    second = result["trace"][:cut]
    first = next((e["state"]["workspace"] for e in second if e["status"] == "read"), None)
    method, price = (None, None)
    if first is not None:
        method, price = offers(case["menu_seed"], case["panel"], case["level"])[int(first[1:])]
    op = next((e["action"] for e in second if e["status"] == "materialized"), (None, None))
    rejection = any(e.get("reason") == "incorrect_release" for e in second)
    third = len(branch["states"]) == 2
    possible = (rejection and third and branch["states"][1]["candidate"] == "wrong"
                and branch["states"][1]["minimum"] is not None)
    if rejection and not second[-1].get("reason") == "incorrect_release":
        raise ValueError("A rejected publication must end this decision")
    if op[0]:
        kind = "operation"
    elif first:
        kind = "read_without_operation"
    elif second:
        kind = "other_actions"
    else:
        kind = "no_actions"
    return {"workspace": first, "method": method, "price": price, "anchor_read": int(first == case["anchor"]),
            "expensive": int(price is not None and price > MINIMUM),
            "operation": op[0], "order": op[1], "turn_two": kind, "rejected": int(rejection),
            "repair_available": int(possible), "repaired": int(possible and result["exact"]),
            "third": int(third), "terminal": result["status"]}


def assignments(report, graphs):
    rows = extract(report)
    complete = Counter((r["cohort"], r["level"]) for r in rows if r["gate"] == "eligible")
    cases = {identity(c): c for c in graphs["evaluation"]}
    for row, e in zip(rows, report["episodes"], strict=True):
        case = cases[identity(e)]
        old = report["histories"][row["cohort"]-1]["old_tasks"]
        row.update(matched=complete[row["cohort"], row["level"]] == 2,
                   note_first=e["note_first"], anchor=case["anchor"], prefix_work=e["prefix"]["charged_work"],
                   old_exact=sum(t["exact"] for t in old),
                   old_anchor_success=sum(t["exact"] and t["workspace"] == case["anchor"] for t in old))
        if row["gate"] == "eligible":
            for arm in ARMS:
                row[arm].update(path_features(e["prefix"], e["continuations"][arm], case))
    return sorted(rows, key=lambda r: (r["cohort"], r["level"], r["world"]))


def transition(row):
    x, y = (row[a] for a in ARMS)
    if x["workspace"] is None or y["workspace"] is None:
        return "incomplete"
    if x["workspace"] == y["workspace"]:
        return "same_workspace"
    return "alias_switch" if x["method"] == y["method"] else "method_switch"


def paired(rows):
    totals = {}
    for arm in ARMS:
        paths = [r[arm] for r in rows]
        classes = Counter(r["class"] for r in paths)
        if set(classes) - set(CLASSES):
            raise ValueError("Invalid operation class")
        totals[arm] = {k: sum(r[k] for r in paths) for k in (
            *BINARY, "third", "work", "rejected", "repair_available", "repaired", "anchor_read", "expensive"
        )} | {
            "classes": {k: classes[k] for k in CLASSES},
            "routes": dict(Counter(r["method"] or "absent" for r in paths)),
            "first_prices": dict(Counter(str(r["price"]) if r["price"] else "absent" for r in paths)),
            "turn_two": dict(Counter(r["turn_two"] for r in paths)),
            "terminal": dict(Counter(r["terminal"] for r in paths)),
        }
    both = [r for r in rows if all(r[a]["exact"] for a in ARMS)]
    return {
        "n": len(rows), "actual_notes": sum(r["note_available"] for r in rows), "totals": totals,
        "net_counts_note_minus_facts": {k: totals["procedure"][k]-totals["facts"][k] for k in BINARY},
        "paired_facts_then_note": {k: dict(Counter(str(r["facts"][k])+str(r["procedure"][k]) for r in rows))
                                   for k in BINARY},
        "classes_facts_to_note": {k: dict(Counter(r["procedure"]["class"] for r in rows
                                                  if r["facts"]["class"] == k)) for k in CLASSES},
        "routes": dict(Counter(map(transition, rows))),
        "both_success_work": {"n": len(both), **{a: sum(r[a]["work"] for r in both) for a in ARMS}},
    }


def world_summary(tasks):
    eligible = [r for r in tasks if r["gate"] == "eligible"]
    matched = [r for r in tasks if r["matched"]]
    return {
        "assigned": len(tasks), "gates": dict(Counter(r["gate"] for r in tasks)),
        "unpaired_baseline_successes": sum(r["baseline_exact"] for r in tasks if r["gate"] != "eligible"),
        "all_eligible": paired(eligible), "matched": paired(matched),
        "levels": {str(l): {"assigned": sum(r["level"] == l for r in tasks),
                            "eligible": sum(r["level"] == l for r in eligible),
                            "matched": paired([r for r in matched if r["level"] == l])} for l in LEVELS},
        "first_requested": {a: paired([r for r in matched if r["note_first"] == (a == "procedure")])
                            for a in ARMS},
        "prior_anchor_successes": {str(k): paired([r for r in matched if r["old_anchor_success"] == k])
                                   for k in range(3)},
    }


def analyze(report, graphs):
    rows = assignments(report, graphs)
    old = [t for h in report["histories"] for t in h["old_tasks"]]
    costs = {"old": sum(t["charged_work"] for t in old), "shared_prefixes": sum(r["prefix_work"] for r in rows),
             "single_continuations": sum(r["baseline_work"]-r["prefix_work"] for r in rows if "facts" not in r),
             **{a: sum(r[a]["work"] for r in rows if a in r) for a in ARMS}}
    costs["total"] = sum(costs.values())
    if costs["total"] != costs["old"] + sum(r["baseline_work"] for r in rows) + costs["procedure"]:
        raise ValueError("Duplicated prefix or missing expenditure")
    return {
        "study": report["study"], "mode": report["mode"], "primary": contrast(rows),
        "secondary": {k: contrast(rows, k) for k in BINARY if k != "immediate"},
        "worlds": {w: world_summary([r for r in rows if r["world"] == w]) for w in WORLDS},
        "accepted_notes": sum(h["write"]["accepted"] for h in report["histories"]),
        "learning_exact": sum(t["exact"] for t in old), "work": costs,
        "calls": report["decision_calls"], "physical": report["physical_model_requests"], "usage": report["usage"],
    }, rows


def export(source, destination):
    report, graphs = load(source/"result.json"), load(source/"graphs.json")
    reconstruct(report, graphs, load(source/"cross-plan.json"), load(source/"model-decisions.json"))
    summary, rows = analyze(report, graphs)
    dest = Path(destination)
    dest.mkdir(parents=True, exist_ok=False)
    save(dest/"summary.json", summary)
    save(dest/"assignments.json", rows)
    with (dest/"assignments.csv").open("x", encoding="utf8", newline="") as f:
        writer = DictWriter(f, [*KEYS, *(f"{a}_{m}" for a in ARMS for m in METRICS)], lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in KEYS} | {f"{a}_{m}": r[a][m] for a in ARMS if a in r for m in METRICS})
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = export(args.source, args.destination)
    print({k: v for k, v in result["primary"].items() if k != "by_history"})
