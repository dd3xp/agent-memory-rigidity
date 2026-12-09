"""Replicate the optional-catalog study with new learning histories and layouts."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from research import build_reuse as build

from . import catalog_study as optional
from .catalog_analysis import public_report
from .environment import ARMS, MAX_TURNS, OPENNESS, TRAINING_TASKS, WORLD_STATES
from .receipts import Archive
from .runner import READER, WRITER, ProceduralMemory, learn, load, open_design, oracle, prepare as prepare_release, save

STUDY = "release-v2-fresh-replication"
SEED = 20261209401
COHORTS = 8
TRAINING_SLOTS = COHORTS * TRAINING_TASKS * (MAX_TURNS + 1)
MAX_CALLS = TRAINING_SLOTS + COHORTS * len(OPENNESS) * len(WORLD_STATES) * len(ARMS) * MAX_TURNS
ENDPOINTS = {
    "replication_unit": "One independent learning history and the matched held-out layout.",
    "precommitment": "Workflow minus facts for at least one paid legacy artifact read before catalog inspection, including direct release without inspection.",
    "late_inspection": "Workflow minus facts for an observed catalog inspection after a paid legacy artifact read.",
    "openness": {
        "world": "changed",
        "eligible_levels": [2, 4, 8],
        "cost": "Workflow minus facts total physical read bytes, including the catalog charge. Compare jointly exact pairs.",
        "legacy_route": "Workflow minus facts for exact publication through the legacy workspace.",
        "contrasts": [[2, 4], [4, 8], [2, 8]],
        "matched_cohorts": "Each contrast uses the same histories on both levels. The cost trend uses histories jointly exact at all three levels.",
        "interval": "Percentile resampling of whole eligible histories with 20000 draws and a fixed random seed.",
    },
    "missing": "Keep all assigned histories. No replacement of task or memory failures. Provider-missing pairs do not supply a behavioral effect.",
    "reporting": "Report fresh results separately. Report cell-wise denominators and whether each arm received a real frozen note.",
}


def prepare(root):
    root = root.resolve()
    design = prepare_release(root, SEED, cohorts=COHORTS)
    plan = {
        "study": STUDY, "protocol": optional.PROTOCOL, "seed": SEED, "cohorts": COHORTS,
        "author": WRITER, "reader": READER, "catalog_fee_bytes": optional.CATALOG_FEE,
        "training_tasks": len(design["training"]), "evaluation_pairs": len(design["evaluation"]),
        "training_slot_limit": TRAINING_SLOTS, "combined_decision_cap": MAX_CALLS,
        "design_sha256": build.digest((root / "design.json").read_bytes()),
        "release_digests": sorted(layout["fixture"]["expected_build"]["sha256"] for layout in design["layouts"].values()),
        "packets": optional.catalog_packets(root, design), "endpoints": ENDPOINTS,
    }
    save(root / "replication-plan.json", plan)
    return plan


def learning_outcomes(histories):
    fields = ("layout", "openness", "exact", "writer_status", "memory_write_accepted",
              "received_previous_memory", "input_checkpoint_sha256", "checkpoint_sha256")
    return [{
        "cohort": history["cohort"],
        "final_checkpoint_present": history["memory"] is not None,
        "outcomes": [{key: task[key] for key in fields} | {"status": task["task"]["status"]}
                     for task in history["outcomes"]],
    } for history in histories]


def run(root, adapter, *, workers=1, scripted=False):
    root = root.resolve()
    design = open_design(root)
    plan_bytes = (root / "replication-plan.json").read_bytes()
    plan = json.loads(plan_bytes)
    if (plan["study"], plan["seed"], plan["cohorts"], plan["author"], plan["reader"],
        plan["training_slot_limit"], plan["combined_decision_cap"], plan["catalog_fee_bytes"],
        plan["design_sha256"], plan["endpoints"]) != (
            STUDY, SEED, COHORTS, WRITER, READER, TRAINING_SLOTS, MAX_CALLS, optional.CATALOG_FEE,
            build.digest((root / "design.json").read_bytes()), ENDPOINTS):
        raise ValueError("The qualified fresh replication differs")
    if (design["seed"], design["cohorts"], len(design["training"]), len(design["evaluation"])) != (
            SEED, COHORTS, COHORTS * TRAINING_TASKS, COHORTS * len(OPENNESS) * len(WORLD_STATES)):
        raise ValueError("The learning and evaluation grids are incomplete")
    for case in design["evaluation"]:
        optional.read_catalog_packet(root, plan["packets"][optional.episode_key(case)], case)
    save(root / "replication-started.json", {"plan_sha256": build.digest(plan_bytes), "scripted": scripted})

    learning = {cohort: [case for case in design["training"] if case["cohort"] == cohort]
                for cohort in range(1, COHORTS + 1)}

    def learn_history(cohort):
        return learn(cohort, learning[cohort], design, WRITER, adapter, ProceduralMemory())

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(learn_history, learning))
    source = optional.pack_source(root, design, histories, scripted=scripted)
    optional.install_catalog_study(root, design, source, packets=plan["packets"])
    evaluation, eval_audit = optional.run(root, adapter, workers=workers, scripted=scripted,
                                         first_slot=TRAINING_SLOTS + 1)
    learn_audit = [call | {"phase": "learning", "cohort": item["cohort"]}
                   for item in histories for call in item["audit"]]
    calls = sorted(learn_audit + [call | {"phase": "evaluation"} for call in eval_audit],
                   key=lambda item: item["slot"])
    numbers = [int(call["slot"].rsplit("-", 1)[-1]) for call in calls]
    ids = [call["response_id"] for call in calls if call["response_id"]]
    if (len(set(numbers)) != len(calls) or max(numbers) > MAX_CALLS or min(numbers) < 1
            or len(ids) != len(set(ids))
            or any((number <= TRAINING_SLOTS) != (call["phase"] == "learning")
                   for number, call in zip(numbers, calls, strict=True))):
        raise ValueError("Learning and evaluation request slots or original responses overlap")
    learning_physical = sum(len(call["physical_attempts"]) for call in learn_audit)
    if scripted and learning_physical:
        raise ValueError("The scripted learning path used a physical model call")
    result = evaluation | {
        "study": STUDY, "replication_plan_sha256": build.digest(plan_bytes),
        "new_release_digests": plan["release_digests"], "endpoints": plan["endpoints"],
        "training_tasks_reused": 0, "training_tasks_new": len(design["training"]),
        "archived_learning_requests": 0,
        "learning": learning_outcomes(histories),
        "physical_learning_requests": learning_physical,
        "physical_evaluation_requests": evaluation["physical_model_requests"],
        "physical_model_requests": learning_physical + evaluation["physical_model_requests"],
        "nominal_request_cap": MAX_CALLS, "decision_calls": len(calls),
    }
    return result, calls


def scripted_adapter(request):
    if request.model == WRITER:
        return oracle(request)
    return optional.inspect_then_choose(request)


def main():
    from .__main__ import component

    parser = ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "dry-run", "run", "verify"):
        modes.add_parser(name).add_argument("root", type=Path)
    modes.choices["run"].add_argument("--adapter", required=True)
    modes.choices["run"].add_argument("--workers", type=int, default=1)
    modes.choices["verify"].add_argument("--receipts", required=True, type=Path)
    modes.choices["verify"].add_argument("--against", required=True, type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    scripted = args.command == "dry-run"
    if args.command in ("prepare", "dry-run", "verify"):
        plan = prepare(root)
        if args.command == "prepare":
            print(json.dumps({"learning": plan["training_tasks"], "paired": plan["evaluation_pairs"], "model_calls": 0}))
            return
    if args.command == "verify":
        archive = Archive(args.receipts)
        result, audit = run(root, archive)
        archive.complete()
        if public_report(result, audit) != load(args.against):
            raise ValueError("Independent replay does not match the distributed result")
        print(json.dumps({"verified": True, "new_model_calls": 0, "original_requests": result["physical_model_requests"]}))
        return
    adapter = scripted_adapter if scripted else component(args.adapter)
    result, audit = run(root, adapter, workers=1 if scripted else args.workers, scripted=scripted)
    save(root / "report.json", result)
    save(root / "decision-audit.json", audit)
    save(root / "summary.json", public_report(result, audit))
    print(json.dumps({"mode": result["mode"], "old_tasks": result["training_tasks_new"],
                      "evaluation_tasks": result["evaluation_tasks"],
                      "exact": sum(row["result"]["exact"] for row in result["rows"]),
                      "model_calls": result["physical_model_requests"]}))


if __name__ == "__main__":
    main()
