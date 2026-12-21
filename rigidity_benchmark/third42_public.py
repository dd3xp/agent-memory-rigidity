"""Reconstruct the fixed-side experiment from bounded choices and receipt counts."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from pathlib import Path

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .incumbent_old_paths import finite_learning, replay
from .incumbent_public import check_ledger
from .runner import load, save
from .third42_design import ATTEMPT_CAP, SOURCE, STUDY, allowed_slots
from .third42_score import compare, path, summarize
from .third42_measures import aggregate, detail


def project(plan, report, audit):
    """Regenerate paths before exposing any row. Never export workflow text or provider responses."""
    allowed = allowed_slots(plan)
    decisions = [dict(slot=r["slot"], terminal=r["outcome"]["terminal"], decision=r["decision"])
                 for r in report["rows"]]
    people = [{k: row[k] for k in ("owner", "deliveries", "note", "staged")}
              for row in report["enrollment"]["rows"]]
    public = dict(study=STUDY, decisions=decisions, enrolled=people,
                  lessons=finite_learning(plan, report["histories"]))
    ledger = []
    for call in audit:
        if any(call[k] != v for k, v in allowed[call["slot"]].items()):
            raise ValueError("Unregistered decision tags")
        attempts = [{k: a[k] for k in ("status", "receipt_sha256", "usage")} for a in call["physical_attempts"]]
        ledger.append(dict(slot=call["slot"], model=call["model"], reported_effort=call["reported_effort"],
                           status=call["status"], physical_attempts=attempts))
    rows, stats, _ = restore(plan, public, ledger)
    if canonical(rows) != canonical(report["rows"]) or stats != summarize(plan, report):
        raise ValueError("Public graph differs from physical outputs")
    return public, ledger


def learning(plan, public):
    people, episodes = public["enrolled"], []
    if (set(public) != {"study", "decisions", "enrolled", "lessons"} or public["study"] != STUDY
            or len(public["lessons"]) != 16):
        raise ValueError("Unexpected publication fields")
    for person, row in zip(plan["acquisition"], people, strict=True):
        owner = person["lesson"]["owner"]
        if (set(row) != {"owner", "note", "staged", "deliveries"} or type(row["owner"]) is not int
                or row["owner"] != owner or type(row["note"]) is not bool or type(row["deliveries"]) is not int
                or row["staged"] is not bool(row["deliveries"] and row["note"])):
            raise ValueError("Invalid history")
        old = [replay(person, i, public["lessons"][2*(owner-1)+i]) for i in range(2)]
        if sum(r["outcome"] == "delivered" for r in old) != row["deliveries"]:
            raise ValueError("Mismatched learning witness")
        episodes.extend(old)
    return episodes, [g["owner"] for g in plan["schedule"] if all(people[i-1]["staged"] for i in g["sources"])]


def restore(plan, public, ledger):
    allowed = allowed_slots(plan)
    episodes, eligible = learning(plan, public)
    rows, stream = [], iter(public["decisions"])
    for g in plan["schedule"]:
        if g["owner"] not in eligible:
            continue
        for item in g["sequence"]:
            state = next(stream, None)
            if not state or set(state) != {"slot", "terminal", "decision"} or state["slot"] != item["slot"]:
                raise ValueError("Missing or unplanned slot")
            row = dict(**item, group=g["name"], decision=state["decision"], outcome=dict(terminal=state["terminal"]))
            row["outcome"] = path(g, row)
            if row["outcome"]["terminal"] != state["terminal"]:
                raise ValueError("Inconsistent submission")
            rows.append(row)
    sentinel = object()
    if next(stream, sentinel) is not sentinel:
        raise ValueError("Additional decision")
    slots = check_ledger(allowed, rows, ledger)
    expected = [k for k, v in allowed.items() if v["phase"] == "acquisition"] + [r["slot"] for r in rows]
    if list(slots) != expected or sum(len(v["physical_attempts"]) for v in slots.values()) > ATTEMPT_CAP:
        raise ValueError("Ledger order or budget differs")
    for old in episodes:
        status = {"model_invalid_tool": "invalid_tool", "model_output_limit": "output_limit",
                  "model_blocked": "blocked"}.get(old["outcome"], "completed")
        if slots[old["slot"]]["status"] != status:
            raise ValueError("Old decision receipt mismatch")
    for p, entry in zip(plan["acquisition"], public["enrolled"], strict=True):
        writer = p["slots"][f'old-{entry["owner"]}-write']
        if entry["note"] and slots[writer]["status"] != "completed":
            raise ValueError("Missing writer receipt")
    return rows, compare(plan, eligible, rows), episodes


def costs(plan, ledger):
    slots = allowed_slots(plan)
    groups = defaultdict(list)
    for call in ledger:
        spec = slots[call["slot"]]
        if spec["phase"] == "acquisition":
            name = "write" if int(call["slot"].split("-")[1]) % 3 == 0 else "old"
        else:
            name = ("changed_" if spec["changed"] else "stable_") + spec["arm"]
        groups["all"].append(call)
        groups[name].append(call)
    data = {}
    for arm, group in groups.items():
        failed = [dict(c, physical_attempts=c["physical_attempts"][:-1]) for c in group
                  if len(c["physical_attempts"]) > 1]
        extra = usage_summary(failed).get(SOURCE)
        data[arm] = dict(**usage_summary(group)[SOURCE],
                         echoed_high=sum(r["reported_effort"] == "high" for r in group),
                         retried_calls=len(failed), recovered_attempts=sum(len(c["physical_attempts"]) for c in failed),
                         failed_usage_subset=extra)
    return data


COLUMNS = ("slot", "scene", "group", "window", "position", "width", "goal", "arm", "writer", "old",
           "terminal", "workspace", "first", "method", "product", "label", "catalog", "work", "output")


def derive(source, output):
    plan = load(source/"plan.json")
    ledger = load(source/"model-decisions.json")
    rows, stats, lessons = restore(plan, load(source/"actions.json"), ledger)
    save(output/"scores.json", stats)
    save(output/"learning.json", lessons)
    save(output/"strata.json", aggregate(rows, stats, ledger))
    save(output/"costs.json", costs(plan, ledger))
    save(output/"paths.json", {r["slot"]: r["outcome"] for r in rows})
    with (output/"decisions.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(detail(rows, stats, ledger))
    return dict(paths=len(rows), reproduced_sha256=digest(canonical(rows)), primary=stats["registered"])


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(derive(args.source, args.output))
