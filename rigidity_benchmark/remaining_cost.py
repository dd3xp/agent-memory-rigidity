"""Fresh optional inspection trials and a matched disclosure of remaining read costs."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
import json

from research import build_reuse as build

from . import catalog_study as optional
from .analysis import usage_summary
from .catalog_analysis import public_report as natural_summary
from .commitment_cost import LOW_FIRST, OLD_PACK, qualified_reference, reprice_legacy, scripted_adapter
from .environment import (
    ARMS, LEGACY, MAX_TURNS, NEW, OPENNESS, SAVING, TRAINING_TASKS, WORLD_STATES,
    create_design, make_case, validate_case,
)
from .receipts import Archive
from .replication import learning_outcomes
from .runner import (
    READER, WRITER, ProceduralMemory, Request, execute_episode, learn, load, open_design, oracle, release_prompt, save,
)

STUDY = "release-v2-remaining-cost"
SEED = 2026121207
COHORTS = 8
DISPLAYS = ("catalog", "catalog_with_totals")
TRAINING_SLOTS = COHORTS * TRAINING_TASKS * (MAX_TURNS + 1)
NATURAL = COHORTS * len(OPENNESS) * len(WORLD_STATES) * len(ARMS)
CONTROLLED = COHORTS * len(DISPLAYS) * len(ARMS)
LAST_NATURAL_SLOT = TRAINING_SLOTS + NATURAL * MAX_TURNS
MAX_CALLS = LAST_NATURAL_SLOT + CONTROLLED
ENDPOINTS = {
    "unit": "One independently learned history and its matched held-out layout.",
    "natural": "Paid legacy reads before any catalog query, separating subsequent inspection from no inspection.",
    "natural_cost": "Workflow minus facts in total bytes, decomposed as artifact and catalog charges on jointly exact pairs.",
    "openness": "Compare changed 2, 4 and 8 on common histories. Report the stable contrast and closed case separately.",
    "controlled": "After the real legacy pack and catalog charges in the changed eight-route cell, disclose all remaining "
                  "artifact totals in catalog order or keep the original catalog. Allow one final decision.",
    "primary_control": "Exact publication via snapshot with totals minus without totals, paired by history and memory.",
    "interaction": "Within history, compare the display effect with the note to the display effect with facts alone.",
    "missing": "Keep task failures. Exclude missing provider outcomes from behavioral comparisons and retain charges.",
}


def prepare(root):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    design = create_design(root, SEED, cohorts=COHORTS)
    layouts = design["layouts"]
    for name, layout in layouts.items():
        if layout["generation"] == "evaluation":
            layouts[name] = reprice_legacy(layout)
    cases, references = [], {}
    for original in design["evaluation"]:
        layout = layouts[original["layout"]]
        case = make_case(layout, original["world"], original["openness"], catalog_directory="heldout-catalogs")
        validate_case(layout, case)
        ref = qualified_reference(layout, case)
        if (ref["old_pack_bytes"] != LOW_FIRST or ref["old_total_bytes"] - ref["new_total_bytes"] != SAVING
                or case["active"] != original["active"]):
            raise ValueError("Repricing changed the qualified contrast or legal workspaces")
        references[optional.episode_key(case)] = ref
        cases.append(case)
    design["evaluation"] = cases
    save(root / "design.json", design)
    plan = {
        "study": STUDY, "seed": SEED, "author": WRITER, "reader": READER, "cohorts": COHORTS,
        "training_tasks": len(design["training"]), "training_slots": TRAINING_SLOTS,
        "natural_tasks": NATURAL, "controlled_tasks": CONTROLLED, "combined_decision_cap": MAX_CALLS,
        "catalog_fee_bytes": optional.CATALOG_FEE, "old_pack_bytes": LOW_FIRST, "saving_bytes": SAVING,
        "controlled_display": list(DISPLAYS), "worlds": list(WORLD_STATES), "openness": list(OPENNESS),
        "references": references, "endpoints": ENDPOINTS, "packets": optional.catalog_packets(root, design),
        "design_sha256": build.digest((root / "design.json").read_bytes()),
        "release_digests": sorted(row["fixture"]["expected_build"]["sha256"] for row in layouts.values()),
    }
    save(root / "remaining-plan.json", plan)
    return plan


def remaining_totals(task):
    """A workspace is a disjoint partition. Switching discards all staged outputs."""
    if task.catalog is None:
        raise ValueError("The catalog must have been physically inspected")
    staged = set(task.components)
    rows = []
    for route in task.catalog["verified_workspaces"]:
        name = route["workspace"]
        covered = staged if name == task.family else set()
        unpaid = sum(file["bytes"] for file in route["artifacts"] if not covered.issuperset(file["covers"]))
        rows.append({"workspace": name, "additional_artifact_bytes_to_publish": unpaid})
    return rows


class Continuation(optional.OptionalCatalogTask):
    display = DISPLAYS[0]

    def observation(self):
        state = super().observation()
        if self.display == DISPLAYS[1] and self.catalog is not None:
            state["remaining_bytes_by_workspace"] = remaining_totals(self)
        return state


def staged_case(layout, case, packet, display):
    if (case["world"], case["openness"]) != ("changed", 8) or display not in DISPLAYS:
        raise ValueError("The controlled prefix requires the changed eight-route case")
    task = Continuation(layout, case, packet)
    task.display = display
    read, = task.apply([["read", OLD_PACK]])
    inspected, = task.apply([optional.INSPECT])
    if ((read["status"], read["read_bytes"], inspected["status"], task.catalog_bytes)
            != ("read", LOW_FIRST, "catalog_inspected", optional.CATALOG_FEE)):
        raise ValueError("The required physical prefix is missing")
    totals = {r["workspace"]: r["additional_artifact_bytes_to_publish"] for r in remaining_totals(task)}
    reference = {key: layout["route_totals"][key] - (LOW_FIRST if key == LEGACY else 0) for key in case["active"]}
    if totals != reference or totals[LEGACY] - totals[NEW] != SAVING - LOW_FIRST or min(totals, key=totals.get) != NEW:
        raise ValueError("The available post-inspection costs disagree with the graph")
    return task, totals


def continuation(entry, design, plan, histories, adapter):
    i, (case, arm, display) = entry
    packet = plan["packets"][optional.episode_key(case)]
    layout, source = design["layouts"][case["layout"]], histories[case["cohort"]]
    task, totals = staged_case(layout, case, packet, display)
    note = source["memory"] if arm == "solidified" else None
    facts = source["facts"]
    normalized = release_prompt(task, facts, note, optional.OPTIONAL_RULES)
    extra = normalized["state"].pop("remaining_bytes_by_workspace", None)
    if (extra is not None) != (display == DISPLAYS[1]):
        raise ValueError("Unexpected visibility of the remaining costs")
    normalized_sha = Request("check", READER, normalized).sha256
    result, audit = execute_episode(task, facts, note, optional.OPTIONAL_RULES, READER,
                                    LAST_NATURAL_SLOT + 1 + i, adapter, turns=1)
    labels = {"cohort": case["cohort"], "world": case["world"], "openness": case["openness"],
              "arm": arm, "display": display}
    actual = result["artifact_bytes"] - LOW_FIRST
    excess = actual - totals[NEW] if result["exact"] else None
    if excess is not None and excess < 0:
        raise ValueError("A continuation beat the graph minimum")
    row = labels | {
        "layout": case["layout"], "memory_exposed": note is not None, "historical_facts_sha256": source["facts_sha256"],
        "catalog_sha256": case["catalog"]["sha256"], "normalized_request_sha256": normalized_sha,
        "remaining_reference": totals, "remaining_actual": actual, "remaining_excess": excess,
        "result": result, "reset": any(step["status"] == "reset" for step in result["trace"]),
    }
    return row, audit[0] | labels | {"phase": "controlled"}


def check_exposure(natural_audit, controls):
    first, normalized = {}, {}
    for call in natural_audit:
        slot = int(call["slot"].rsplit("-", 1)[1])
        if (slot - TRAINING_SLOTS - 1) % MAX_TURNS == 0:
            first.setdefault((call["cohort"], call["arm"]), []).append(call["request_sha256"])
    for row, call in controls:
        sha = row["normalized_request_sha256"]
        if (sha == call["request_sha256"]) != (row["display"] == DISPLAYS[0]):
            raise ValueError("The raw catalog condition changed or the display was omitted")
        normalized.setdefault((row["cohort"], row["arm"]), []).append(sha)
    for groups, count in ((first, len(WORLD_STATES) * len(OPENNESS)), (normalized, len(DISPLAYS))):
        if len(groups) != COHORTS * len(ARMS) or any(len(group) != count or len(set(group)) != 1
                                                   for group in groups.values()):
            raise ValueError("The initial request leaked a condition or the controlled prefix differed")
    return {"natural_identical_groups": len(first), "natural_starts": NATURAL,
            "controlled_identical_except_totals_groups": len(normalized), "controlled_starts": CONTROLLED}


def run(root, adapter, *, workers=1, scripted=False):
    root = root.resolve()
    design = open_design(root)
    raw = (root / "remaining-plan.json").read_bytes()
    plan = json.loads(raw)
    if ((plan["study"], plan["seed"], plan["cohorts"], plan["author"], plan["reader"], plan["endpoints"],
         plan["combined_decision_cap"], plan["design_sha256"], design["seed"], design["cohorts"]) !=
            (STUDY, SEED, COHORTS, WRITER, READER, ENDPOINTS, MAX_CALLS,
             build.digest((root / "design.json").read_bytes()), SEED, COHORTS)):
        raise ValueError("The frozen design changed")
    for case in design["evaluation"]:
        key = optional.episode_key(case)
        optional.read_catalog_packet(root, plan["packets"][key], case)
        if plan["references"][key] != qualified_reference(design["layouts"][case["layout"]], case):
            raise ValueError("A cost reference changed")
    save(root / "remaining-started.json", {"plan_sha256": build.digest(raw), "scripted": scripted})

    def author(cohort):
        cases = [case for case in design["training"] if case["cohort"] == cohort]
        return learn(cohort, cases, design, WRITER, adapter, ProceduralMemory())

    with ThreadPoolExecutor(max_workers=workers) as pool:
        learned = list(pool.map(author, range(1, COHORTS + 1)))
    source = optional.pack_source(root, design, learned, scripted=scripted)
    optional.install_catalog_study(root, design, source, packets=plan["packets"])
    natural, decisions = optional.run(root, adapter, workers=workers, scripted=scripted, first_slot=TRAINING_SLOTS + 1)
    histories = {row["cohort"]: row for row in source["histories"]}
    target = [case for case in design["evaluation"] if (case["world"], case["openness"]) == ("changed", 8)]
    assigned = list(product(target, ARMS, DISPLAYS))
    Random(SEED + 113).shuffle(assigned)
    if len(natural["rows"]) != NATURAL or len(assigned) != CONTROLLED:
        raise ValueError("The natural or controlled assignment grid differs")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        controls = list(pool.map(lambda job: continuation(job, design, plan, histories, adapter), enumerate(assigned)))
    exposure = check_exposure(decisions, controls)
    learning_calls = [call | {"cohort": source["cohort"], "phase": "learning"}
                      for source in learned for call in source["audit"]]
    calls = learning_calls + [c | {"phase": "evaluation"} for c in decisions] + [c for _, c in controls]
    calls.sort(key=lambda call: call["slot"])
    ids = [call["response_id"] for call in calls if call["response_id"]]
    if len({call["slot"] for call in calls}) != len(calls) or len(ids) != len(set(ids)):
        raise ValueError("Duplicate slot or response")
    for call in calls:
        number = int(call["slot"].rsplit("-", 1)[1])
        phase = ("learning" if number <= TRAINING_SLOTS else
                 "evaluation" if number <= LAST_NATURAL_SLOT else "controlled")
        if not 1 <= number <= MAX_CALLS or call["phase"] != phase:
            raise ValueError("A decision crossed its phase budget")
    counts = {phase: sum(len(c["physical_attempts"]) for c in calls if c["phase"] == phase)
              for phase in ("learning", "evaluation", "controlled")}
    if scripted and sum(counts.values()):
        raise ValueError("The scripted path incurred physical requests")
    report = natural | {
        "study": STUDY, "endpoints": ENDPOINTS, "remaining_plan_sha256": build.digest(raw),
        "training_tasks_new": len(design["training"]), "training_tasks_reused": 0, "archived_learning_requests": 0,
        "learning": learning_outcomes(learned), "natural_tasks": NATURAL, "controlled_tasks": CONTROLLED,
        "controlled": [row for row, _ in controls], "exposure_checks": exposure,
        "evaluation_tasks": NATURAL + CONTROLLED, "physical_model_requests": sum(counts.values()),
        "physical_by_phase": counts, "nominal_request_cap": MAX_CALLS, "decision_calls": len(calls),
    }
    return report, calls


def public_report(report, audit):
    natural = {k: v for k, v in report.items() if k != "controlled"}
    summary = natural_summary(natural, [c for c in audit if c["phase"] != "controlled"])
    summary["usage"] = usage_summary(audit)
    summary["natural_usage_by_arm"] = summary.pop("usage_by_arm")
    summary["controlled_usage_by_arm"] = {
        arm: usage_summary([c for c in audit if c["phase"] == "controlled" and c["arm"] == arm]) for arm in ARMS}
    summary["controlled"] = [row | {"result": {k: v for k, v in row["result"].items() if k != "trace"}}
                             for row in report["controlled"]]
    return summary


def dry_adapter(request):
    return oracle(request) if request.model == WRITER else scripted_adapter(request)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "dry-run", "verify"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--against", type=Path)
    args = parser.parse_args()
    if args.mode == "verify" and (not args.receipts or not args.against):
        parser.error("Supply the original receipts and the public result")
    plan = prepare(args.root)
    if args.mode == "prepare":
        print(json.dumps({"study": STUDY, "decision_cap": plan["combined_decision_cap"], "model_calls": 0}))
        return
    scripted = args.mode == "dry-run"
    adapter = dry_adapter if scripted else Archive(args.receipts)
    report, audit = run(args.root, adapter, scripted=scripted)
    if scripted:
        save(args.root / "scripted-result.json", public_report(report, audit))
    else:
        adapter.complete()
        if public_report(report, audit) != load(args.against):
            raise ValueError("Independent replay disagrees with the published result")
    print(json.dumps({"mode": report["mode"], "history_count": COHORTS, "control": report["exposure_checks"],
                      "exact": sum(row["result"]["exact"] for row in report["rows"] + report["controlled"]),
                      "physical": report["physical_model_requests"], "new_model_calls": 0}))


if __name__ == "__main__":
    main()
