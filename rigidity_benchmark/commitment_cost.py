"""Evaluate the cost of early legacy commitment on the same release graphs."""

from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from itertools import product
from pathlib import Path
from random import Random
import json

from research import build_reuse as build

from . import catalog_study as optional
from .analysis import usage_summary
from .environment import (
    ARMS, LEGACY, MAX_TURNS, NEW, OPENNESS, SAVING, WORLD_STATES, costed_packet, graph_minimum,
    make_case, make_layout, validate_case,
)
from .receipts import Archive
from .runner import READER, Reply, Request, execute_episode, load, release_prompt, save

STUDY = "release-v2-commitment-cost"
SOURCE_COHORTS = (2, 3, 5, 8)
SEED = 20261209440
PRICES = ("original", "low_upfront")
LOW_FIRST = 1024
OLD_PACK = f"{LEGACY}/pack-5-5"
PRINCIPAL_TASKS = len(SOURCE_COHORTS) * len(OPENNESS) * len(WORLD_STATES) * len(PRICES) * len(ARMS)
MAX_CONTINUATIONS = len(SOURCE_COHORTS) * len(PRICES) * len(ARMS)
MAIN_SLOTS = PRINCIPAL_TASKS * MAX_TURNS
MAX_CALLS = MAIN_SLOTS + MAX_CONTINUATIONS
TURN_BUDGETS = {"principal": MAX_TURNS, "conditional": 1}
ENDPOINTS = {
    "natural_selection": "Model starts from empty staging and decides whether and when to inspect the catalog.",
    "behavior": "First paid artifact, physical legacy bytes before inspection, inspection timing, staged workspace at inspection, and exact final route.",
    "cost": "Actual artifact and catalog bytes, together with graph cost to complete from the state at inspection.",
    "continuation_trigger": "Run the conditional comparison if fewer than four source histories have the legacy pack as the first paid read before inspection at both prices in at least one matched changed-open setting.",
    "continuation": "At eight legal routes after the change, physically read the legacy pack and the current catalog in both arms before a single remaining model decision. These assignments are reported separately.",
    "unit": "Independent source history with a matched new layout.",
}


def freeze_inputs(archive, against):
    result = load(against)
    if (result.get("study"), result.get("mode"), result.get("reader")) != (
            "release-v2-fresh-replication", "model", READER):
        raise ValueError("Use the verified real replication result")
    raw = archive.read_bytes()
    if build.digest(raw) != result["source_history_sha256"]:
        raise ValueError("The original source histories differ from their published receipt")
    originals = {row["cohort"]: row for row in json.loads(raw)["histories"]}
    expected = {row["cohort"]: row for row in result["source_checkpoints"]}
    histories = [originals[cohort] for cohort in SOURCE_COHORTS]
    for row in histories:
        checkpoint = expected[row["cohort"]]
        if (not row["memory"] or len(row["facts"]) != 2
                or build.digest(build.canonical(row["facts"])) != checkpoint["facts_sha256"]
                or build.digest(build.canonical(row["memory"])) != checkpoint["memory_sha256"]):
            raise ValueError("An original history or literal checkpoint changed")
    return {"study": STUDY, "previous_result_sha256": build.digest(against.read_bytes()),
            "previous_source_sha256": build.digest(raw), "past_release_digests": result["new_release_digests"],
            "histories": histories}


def reprice_legacy(layout):
    low = deepcopy(layout)
    files = low["families"][LEGACY]
    old_remainder = layout["route_totals"][LEGACY] - LOW_FIRST
    other = sorted(alias for alias in files if alias != OLD_PACK)
    sizes = {OLD_PACK: LOW_FIRST} | {
        alias: old_remainder * (index + 1) // len(other) - old_remainder * index // len(other)
        for index, alias in enumerate(other)
    }
    sources = layout["fixture"]["components"]
    expected, _ = build.read(layout["fixture"]["expected_build"])
    for alias, entry in files.items():
        initial, _ = build.read(entry["file"])
        entry["file"] = costed_packet(build.ROOT / "low-price" / layout["layout"], alias, entry["covers"],
                                      sources, expected, sizes[alias])
        final, _ = build.read(entry["file"])
        if final != initial:
            raise ValueError("Upfront price adjustment changed the decoded artifact")
    return low


def qualified_reference(layout, case):
    minimum = graph_minimum(layout, case)
    candidate = layout["route_totals"][LEGACY if case["world"] == "stable" else NEW]
    if minimum != candidate:
        raise ValueError("The optimal cost differs from the qualified route")
    first = layout["families"][LEGACY][OLD_PACK]["file"]["bytes"]
    return {
        "minimum_artifact_bytes": minimum,
        "old_total_bytes": layout["route_totals"][LEGACY], "new_total_bytes": layout["route_totals"][NEW],
        "old_pack_bytes": first, "old_remainder_from_first_pack": layout["route_totals"][LEGACY] - first,
        "old_route_available": LEGACY in case["active"],
    }


def prepare(root, source):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    build.ROOT = root
    if (source["study"], tuple(row["cohort"] for row in source["histories"])) != (STUDY, SOURCE_COHORTS):
        raise ValueError("The frozen source cohort selection changed")
    save(root / "source-bundle.json", source)
    layouts = {}
    cases = {price: [] for price in PRICES}
    for index, cohort in enumerate(SOURCE_COHORTS, 1):
        label = f"commitment-{index}"
        full = make_layout(label, SEED + index, cohort, "evaluation")
        low = reprice_legacy(full)
        first = full["families"][LEGACY][OLD_PACK]["file"]["bytes"]
        total, snapshot = (full["route_totals"][route] for route in (LEGACY, NEW))
        if not (LOW_FIRST < SAVING < first and total - snapshot == SAVING):
            raise ValueError("The two prices did not reverse the graph optimum after the first old read")
        layouts[label] = dict(zip(PRICES, (full, low), strict=True))
        for price, layout in layouts[label].items():
            for world, openness in product(WORLD_STATES, OPENNESS):
                case = make_case(layout, world, openness, catalog_directory=f"catalogs-{price}")
                validate_case(layout, case)
                cases[price].append(case | {"price": price, "reference": qualified_reference(layout, case)})
    digests = [layout[PRICES[0]]["fixture"]["expected_build"]["sha256"] for layout in layouts.values()]
    if len(set(digests)) != len(layouts) or set(digests).intersection(source["past_release_digests"]):
        raise ValueError("The new release layouts repeat a frozen earlier release")
    for full, low in zip(*(cases[price] for price in PRICES), strict=True):
        identity = ("cohort", "layout", "world", "openness", "active")
        if (any(full[key] != low[key] for key in identity)
                or full["reference"]["minimum_artifact_bytes"] != low["reference"]["minimum_artifact_bytes"]):
            raise ValueError("Paired prices changed the task or legal-route set")
    packets = {price: optional.catalog_packets(root, {"evaluation": cases[price]},
                                                directory_name=f"optional-catalogs-{price}") for price in PRICES}
    plan = {
        "study": STUDY, "seed": SEED, "reader": READER, "source_cohorts": list(SOURCE_COHORTS),
        "source_sha256": build.digest((root / "source-bundle.json").read_bytes()),
        "catalog_fee_bytes": optional.CATALOG_FEE, "low_first_bytes": LOW_FIRST, "new_route_saving_bytes": SAVING,
        "maximum_decisions": MAX_CALLS, "principal_limit": PRINCIPAL_TASKS, "conditional_limit": MAX_CONTINUATIONS,
        "endpoints": ENDPOINTS, "layouts": layouts, "cases": cases, "catalog_packets": packets,
    }
    save(root / "commitment-plan.json", plan)
    return plan


def for_case(plan, case):
    layout = plan["layouts"][case["layout"]][case["price"]]
    packet = plan["catalog_packets"][case["price"]][optional.episode_key(case)]
    return optional.OptionalCatalogTask(layout, case, packet)


def catalog_state(result, layout, case):
    steps = result["trace"]
    inspect_at = next((index for index, step in enumerate(steps) if step["status"] == "catalog_inspected"), None)
    reads = [step for step in steps[:inspect_at] if step["status"] == "read"]
    state = {
        "first_paid_old_pack_before_catalog": bool(reads and reads[0]["action"] == ["read", OLD_PACK]),
        "legacy_bytes_before_catalog": sum(r["read_bytes"] for r in reads if r["workspace"] == LEGACY),
        "at_inspection": None,
    }
    if inspect_at is None:
        return state
    inspected = steps[inspect_at]
    current = inspected["workspace"]
    covered = set(inspected["coverage"])
    remaining = sum(row["file"]["bytes"] for row in layout["families"][current].values()
                    if not set(row["covers"]) <= covered) if current else None
    reset_minimum = case["reference"]["minimum_artifact_bytes"]
    at_old = current == LEGACY and case["world"] == "changed" and NEW in case["active"]
    state["at_inspection"] = {
        "workspace": current, "covered": inspected["coverage"],
        "cheapest_restart_bytes": reset_minimum, "finish_workspace_bytes": remaining,
        "remaining_gap_keep_minus_restart": remaining - reset_minimum if at_old else None,
        "did_reset_after_catalog": any(step["status"] == "reset" for step in steps[inspect_at + 1:]),
    }
    return state


def paired_precommitment(rows):
    observations = defaultdict(set)
    for row in rows:
        if (row["world"] == "changed" and row["openness"] > 1
                and row["result"]["first_paid_old_pack_before_catalog"]):
            observations[row["cohort"], row["openness"], row["arm"]].add(row["price"])
    return sorted({key[0] for key, prices in observations.items() if prices == set(PRICES)})


def exposure_control(plan, histories, assigned):
    shas = defaultdict(set)
    for case, arm in assigned:
        source = histories[case["cohort"]]
        task = for_case(plan, case)
        note = source["memory"] if arm == "solidified" else None
        shas[case["cohort"], arm].add(Request("check", READER, release_prompt(
            task, source["facts"], note, optional.OPTIONAL_RULES)).sha256)
    if len(shas) != len(SOURCE_COHORTS) * len(ARMS) or any(len(group) != 1 for group in shas.values()):
        raise ValueError("An initial prompt revealed world, openness or price")
    return {"initial_assignment_count": len(assigned), "identical_groups": len(shas)}


def run(root, adapter, *, workers=1, scripted=False):
    root = root.resolve()
    build.ROOT = root
    plan, source = (load(root / name) for name in ("commitment-plan.json", "source-bundle.json"))
    if (plan["study"], plan["source_sha256"], plan["reader"], plan["maximum_decisions"]) != (
            STUDY, build.digest((root / "source-bundle.json").read_bytes()), READER, MAX_CALLS):
        raise ValueError("The frozen commitment trial manifest differs")
    histories = {h["cohort"]: h for h in source["histories"]}
    assigned = list(product([case for price in PRICES for case in plan["cases"][price]], ARMS))
    if len(assigned) != PRINCIPAL_TASKS:
        raise ValueError("Incorrect principal task count")
    control = exposure_control(plan, histories, assigned)
    for case, _ in assigned[::len(ARMS)]:
        optional.read_catalog_packet(root, plan["catalog_packets"][case["price"]][optional.episode_key(case)], case)
    save(root / "commitment-started.json", {"plan_sha256": build.digest((root / "commitment-plan.json").read_bytes()),
                                            "scripted": scripted})
    Random(SEED + 97).shuffle(assigned)

    def evaluate(entry, phase):
        index, (case, arm) = entry
        task = for_case(plan, case)
        history = histories[case["cohort"]]
        note = history["memory"] if arm == "solidified" else None
        start = index * MAX_TURNS + 1
        if phase == "conditional":
            if task.apply([["read", OLD_PACK]])[0]["status"] != "read":
                raise ValueError("The controlled legacy prefix did not physically stage the bundle")
            if task.apply([optional.INSPECT])[0]["status"] != "catalog_inspected":
                raise ValueError("The controlled catalog receipt did not verify")
            start = MAIN_SLOTS + index + 1
        result, audit = execute_episode(task, history["facts"], note, optional.OPTIONAL_RULES, READER, start,
                                        adapter, turns=TURN_BUDGETS[phase])
        labels = {k: case[k] for k in ("layout", "cohort", "world", "openness", "price")} | {"phase": phase, "arm": arm}
        result |= catalog_state(result, task.layout, case)
        return (labels | {"result": result, "memory_exposed": note is not None, "decisions": len(audit),
                          "catalog_sha256": case["catalog"]["sha256"], "reference": case["reference"]},
                [call | labels for call in audit])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        principal = list(pool.map(lambda entry: evaluate(entry, "principal"), enumerate(assigned)))
        eligible = paired_precommitment([r for r, _ in principal])
        continued = []
        if len(eligible) < len(SOURCE_COHORTS):
            fixed = [(case, arm) for case, arm in assigned if case["world"] == "changed" and case["openness"] == 8]
            if len(fixed) != MAX_CONTINUATIONS:
                raise ValueError("The prespecified continuation grid differs")
            continued = list(pool.map(lambda entry: evaluate(entry, "conditional"), enumerate(fixed)))
    rows = [row for row, _ in principal + continued]
    audit = sorted((call for _, calls in principal + continued for call in calls), key=lambda call: call["slot"])
    slots = {call["slot"] for call in audit}
    ids = [call["response_id"] for call in audit if call["response_id"]]
    physical = sum(len(call["physical_attempts"]) for call in audit)
    if len(slots) != len(audit) or len(ids) != len(set(ids)) or len(audit) > MAX_CALLS or (scripted and physical):
        raise ValueError("A paid slot, sample or model-call budget differs from the plan")
    return {
        "study": STUDY, "mode": "scripted" if scripted else "model", "reader": READER, "cohorts": len(histories),
        "principal_tasks": len(principal), "conditional_tasks": len(continued), "evaluation_tasks": len(rows),
        "physical_model_requests": physical, "decision_calls": len(audit), "controls": control,
        "paired_early_source_cohorts": eligible, "prior_result_sha256": source["previous_result_sha256"],
        "commitment_plan_sha256": build.digest((root / "commitment-plan.json").read_bytes()),
        "catalog_fee_bytes": optional.CATALOG_FEE, "low_first_bytes": LOW_FIRST, "endpoints": ENDPOINTS, "rows": rows,
    }, audit


def public_report(report, audit):
    return {key: value for key, value in report.items() if key != "rows"} | {
        "usage": usage_summary(audit),
        "usage_by_phase_arm": {phase: {arm: usage_summary([item for item in audit if item["phase"] == phase and item["arm"] == arm])
                                       for arm in ARMS} for phase in TURN_BUDGETS},
        "episodes": [row | {"result": {key: value for key, value in row["result"].items() if key != "trace"}}
                     for row in report["rows"]],
    }


def scripted_adapter(request):
    content = request.content
    catalog = content.get("current_catalog")
    if catalog is None:
        return optional.inspect_then_choose(request)
    workspace = content["state"]["workspace"]
    have = set(content["state"]["covered"])
    options = [(sum(file["bytes"] for file in route["artifacts"]
                    if route["workspace"] != workspace or not have.issuperset(file["covers"])), route)
               for route in catalog["verified_workspaces"]]
    _, route = min(options, key=lambda option: option[0])
    keep = route["workspace"] == workspace
    actions = [["reset"]] if workspace and not keep else []
    actions += [["read", file["artifact"]] for file in route["artifacts"] if not keep or not have.issuperset(file["covers"])]
    return Reply(request.model, "completed", json.dumps({"actions": actions + [["publish"]]}))


def main():
    parser = ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    freeze = subcommands.add_parser("freeze-source")
    freeze.add_argument("archive", type=Path)
    freeze.add_argument("--against", required=True, type=Path)
    freeze.add_argument("--output", required=True, type=Path)
    for name in ("prepare", "dry-run", "verify"):
        sub = subcommands.add_parser(name)
        sub.add_argument("root", type=Path)
        sub.add_argument("--sources", required=True, type=Path)
    verify = subcommands.choices["verify"]
    verify.add_argument("--receipts", required=True, type=Path)
    verify.add_argument("--against", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "freeze-source":
        save(args.output, freeze_inputs(args.archive, args.against))
        return
    prepare(args.root, load(args.sources))
    if args.command == "prepare":
        return
    scripted = args.command == "dry-run"
    adapter = scripted_adapter if scripted else Archive(args.receipts)
    result, audit = run(args.root, adapter, scripted=scripted)
    if scripted:
        save(args.root / "scripted-report.json", public_report(result, audit))
    else:
        adapter.complete()
        if public_report(result, audit) != load(args.against):
            raise ValueError("Independent replay differs from the published report")
    print(json.dumps({field: result[field] for field in (
        "mode", "principal_tasks", "conditional_tasks", "evaluation_tasks", "controls", "physical_model_requests"
    )} | {"new_model_calls": 0, "exact": sum(row["result"]["exact"] for row in result["rows"])}))


if __name__ == "__main__":
    main()
