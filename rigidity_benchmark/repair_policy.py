"""Exploratory, executable repair control based exclusively on visible tool feedback.

In this physical benchmark the two processing orders are exhaustive. The controller
does not need the contract, world, target, memory, arm label or future responses.
"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import digest
from .competitive_design import identity
from .cross_analysis import safe_step
from .rejection_paths import CURRENT, OLD, V8, V9
from .repair_design import STUDY
from .runner import load, save
from .strategy_lab import build


def alternate(prefix):
    if (len(prefix) < 2 or prefix[-1]["action"] != ["publish"]
            or prefix[-1].get("reason") != "incorrect_release" or prefix[-1]["status"] != "rejected"
            or prefix[-2]["status"] != "materialized" or prefix[-1]["state"]["actions_left"] < 2):
        return None
    command = prefix[-2]["action"]
    other = {OLD: CURRENT, CURRENT: OLD}.get(command[1])
    if other is None:
        return None
    return [[command[0], other], ["publish"]]


def verify_path(root, case, cut, prefix, commands):
    task = build(root, case["records_seed"], case["world"], case["panel"], case["level"],
                 menu_seed=case["menu_seed"])
    if case["families"] != task.families or any(case[k] != v for k, v in task.case.items()):
        raise ValueError("Original data changed")
    for events in (prefix[:cut], prefix[cut:]):
        if not events:
            continue
        actions = [r["action"] for r in events]
        if actions[-1] == ["publish"] and events[-1].get("reason") == "invalid_batch":
            actions.append(["reset"])
        if list(map(safe_step, task.apply(actions))) != events:
            raise ValueError("Public prefix mismatch")
    before = task.result("prefix")["charged_work"]
    task.apply(commands)
    result = task.result("end")
    if not result["exact"] or result["charged_work"] != before + 256:
        raise ValueError("Visible alternate failed or changed cost")
    return result["charged_work"]


def paths(study, e):
    if study == STUDY:
        if not e["continuations"]:
            return
        for arm, row in e["continuations"].items():
            yield arm, e["prefix"]["trace"], row["result"]
    elif study in (V8, V9):
        if len(e["states"]) == 3:
            yield e["arm"], e["result"]["trace"][:e["states"][2]["trace_position"]], e["result"]
    else:
        raise ValueError("Unknown study")


def measure(source):
    verification = load(source / "verification.json")
    for name in ("result.json", "graphs.json"):
        if (verification["status"] != "passed" or digest((source/name).read_bytes())
                != verification["public_projection_and_analysis"][name]["sha256"]):
            raise ValueError("Public data are unverified")
    report = load(source/"result.json")
    study = report["study"]
    cases = {identity(c): c for c in load(source/"graphs.json")["evaluation"]}
    groups, rows = {}, []
    assignments = Counter()
    with TemporaryDirectory() as tmp:
        for e in report["episodes"]:
            if e["probe"] != "natural":
                continue
            first = e["first_slot"]
            base = e["reader_kind"] + "/" + e["world"] + "/"
            if study == STUDY:
                original = {"facts": e["prefix"]} if not e["continuations"] else {
                    a: item["result"] for a, item in e["continuations"].items()}
            else:
                original = {e["arm"]: e["result"]}
            for arm, r in original.items():
                group = groups.setdefault(base + arm, Counter())
                group["assigned"] += 1
                group["original_exact"] += r["exact"]
                group["original_work"] += r["charged_work"]
                assignments[base + arm, identity(e)] += 1
            for arm, prefix, end in paths(study, e):
                commands = alternate(prefix)
                if commands is None:
                    continue
                charge = verify_path(Path(tmp)/f"{first}-{arm}", cases[identity(e)],
                                     e["states"][1]["trace_position"], prefix, commands)
                net = end["charged_work"] - charge
                groups[base + arm].update(eligible=1, added_exact=int(not end["exact"]),
                                          saved_work=net, increased_work=int(net < 0))
                rows.append({"arm": arm, "reader": e["reader_kind"], "world": e["world"], "cohort": e["cohort"],
                             "level": e["level"], "panel": e["panel"], "first_slot": first,
                             "commands": commands, "original_exact": end["exact"], "original_work": end["charged_work"],
                             "alternative_work": charge, "saved_work": net})
    if any(n != 1 for n in assignments.values()):
        raise ValueError("Repeated assignment")
    for x in groups.values():
        for key in ("added_exact", "eligible", "saved_work", "increased_work"):
            x[key] += 0
        x["alternative_exact"] = x["original_exact"] + x["added_exact"]
        x["alternative_work"] = x["original_work"] - x["saved_work"]
    return {"study": study, "type": "offline policy simulation", "new_model_calls": 0, "groups": groups,
            "unit": "Full path within arm. Never add across v10 arms because the prefix is shared.",
            "note": "v10 procedure rows exist only for the prospectively randomized branches.", "rows": rows}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    save(args.output, measure(args.source))
