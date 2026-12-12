"""Paired release study revealing only the initial number of legal workspaces."""

from argparse import ArgumentParser
from collections import defaultdict
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from random import Random
import json

from research import build_reuse as build

from . import catalog_study as optional
from .analysis import usage_summary
from .commitment_cost import LOW_FIRST, qualified_reference, reprice_legacy, scripted_adapter
from .environment import (
    ARMS, MAX_ACTIONS, MAX_TURNS, OPENNESS, SAVING, SHAPES, TRAINING_TASKS,
    WORLD_STATES, create_design, make_case, validate_case,
)
from .receipts import Archive
from .replication import learning_outcomes
from .runner import (
    EFFORT, READER, WRITER, ProceduralMemory, Request, execute_episode,
    learn, load, open_design, oracle, save,
)

STUDY = "release-v2-count-disclosure"
SEED = 2026121219
COHORTS = 4
VISIBILITY = ("hidden", "count_only")
FIELD = "initial_legal_workspace_count"
TRAINING_SLOTS = COHORTS * TRAINING_TASKS * (MAX_TURNS + 1)
CONDITIONS = tuple(product(VISIBILITY, ARMS))
NATURAL = COHORTS * len(OPENNESS) * len(WORLD_STATES) * len(CONDITIONS)
MAX_CALLS = TRAINING_SLOTS + NATURAL * MAX_TURNS
ENDPOINTS = {
    "unit": "One independent history with one held-out layout across all 32 cells.",
    "primary": "First artifact attempt targeted the legacy workspace before inspection, including rejected reads.",
    "contrast": "For each history and level average stable and changed. Compute workflow minus facts, "
                "then count only minus hidden. Compare this contrast at 8 minus 2 routes within history.",
    "secondary": "Report 1 and 4 separately, inspection timing, paid old reads, switches, route choice, "
                 "and physical artifact plus catalog costs on jointly exact pairs.",
    "missing": "Include failures and their actual charges. Omit missing provider decisions from behavior. "
               "A paired contrast requires all contributing cells.",
    "uncertainty": "Show each history and descriptive percentile intervals from resampling complete histories.",
}


@dataclass(frozen=True)
class CountStudy:
    """Frozen study identity and sample size for the same count intervention."""

    name: str
    seed: int
    cohorts: int

    def __post_init__(self):
        if not self.name or self.cohorts < 4 or self.cohorts % len(CONDITIONS):
            raise ValueError("Count studies require whole blocks of four independent histories")

    @property
    def training_slots(self):
        return self.cohorts * TRAINING_TASKS * (MAX_TURNS + 1)

    @property
    def natural_tasks(self):
        return self.cohorts * len(OPENNESS) * len(WORLD_STATES) * len(CONDITIONS)

    @property
    def max_calls(self):
        return self.training_slots + self.natural_tasks * MAX_TURNS


DEFAULT_STUDY = CountStudy(STUDY, SEED, COHORTS)


def schedule(*, spec=DEFAULT_STUDY):
    """Balance all four conditions at every ordinal position and vary cell order."""
    square = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))
    rng = Random(spec.seed + 71)
    cells = list(product(OPENNESS, WORLD_STATES))
    rng.shuffle(cells)
    labels = list(CONDITIONS)
    rng.shuffle(labels)
    jobs = []
    for block in range(len(cells)):
        for i in range(spec.cohorts):
            level, world = cells[(block + i) % len(cells)]
            offset = cells.index((level, world))
            order = square[(offset + i) % len(CONDITIONS)]
            for pos, which in enumerate(order):
                visibility, arm = labels[which]
                jobs.append({
                    "cohort": i + 1, "world": world, "openness": level, "arm": arm,
                    "visibility": visibility, "order_in_cell": pos + 1,
                    "first_slot": spec.training_slots + len(jobs) * MAX_TURNS + 1,
                })
    return jobs


def prepare(root, *, spec=DEFAULT_STUDY):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    design = create_design(root, spec.seed, cohorts=spec.cohorts)
    layouts = design["layouts"]
    for name, layout in layouts.items():
        if layout["generation"] == "evaluation":
            layouts[name] = reprice_legacy(layout)
    cases, refs = [], {}
    for initial in design["evaluation"]:
        layout = layouts[initial["layout"]]
        case = make_case(layout, initial["world"], initial["openness"], catalog_directory="heldout-catalogs")
        validate_case(layout, case)
        ref = qualified_reference(layout, case)
        if (case["active"] != initial["active"] or len(set(case["active"])) != case["openness"]
                or ref["old_pack_bytes"] != LOW_FIRST or ref["old_total_bytes"] - ref["new_total_bytes"] != SAVING):
            raise ValueError("The count, first read price or route advantage changed")
        cases.append(case)
        refs[optional.episode_key(case)] = ref
    design["evaluation"] = cases
    save(root / "design.json", design)
    plan = {
        "study": spec.name, "seed": spec.seed, "cohorts": spec.cohorts, "author": WRITER, "reader": READER,
        "effort": EFFORT, "endpoints": ENDPOINTS, "visibility": list(VISIBILITY), "initial_field": FIELD,
        "training_tasks": len(design["training"]), "natural_tasks": spec.natural_tasks, "combined_decision_cap": spec.max_calls,
        "max_turns": MAX_TURNS, "max_actions": MAX_ACTIONS, "catalog_fee_bytes": optional.CATALOG_FEE,
        "old_pack_bytes": LOW_FIRST, "saving_bytes": SAVING, "schedule": schedule(spec=spec), "references": refs,
        "design_sha256": build.digest((root / "design.json").read_bytes()),
        "release_digests": sorted(row["fixture"]["expected_build"]["sha256"] for row in layouts.values()),
        "packets": optional.catalog_packets(root, design),
    }
    save(root / "count-plan.json", plan)
    return plan


class CountTask(optional.OptionalCatalogTask):
    def __init__(self, layout, case, packet, visibility):
        if visibility not in VISIBILITY or len(set(case["active"])) != case["openness"]:
            raise ValueError("Invalid workspace-count condition")
        self.disclosed = len(case["active"]) if visibility == "count_only" else None
        super().__init__(layout, case, packet)

    def observation(self):
        state = super().observation()
        # Each request reconstructs the observed history without a server-side conversation.
        if self.disclosed is not None:
            state[FIELD] = self.disclosed
        return state


def normalize_initial(request, job):
    content = request.content.copy()
    state = content["state"].copy()
    if "current_catalog" in content or content["actual_tool_receipts"] or state["catalog_read_bytes"]:
        raise ValueError("A fresh episode already contains evidence from this release")
    if job["visibility"] == "count_only":
        count = state.pop(FIELD, None)
        if type(count) is not int or count != job["openness"]:
            raise ValueError("Incorrect disclosure")
    elif FIELD in state:
        raise ValueError("The blind condition disclosed a count")
    return Request(request.slot, request.model, content | {"state": state}).sha256


def exposure_checks(rows, *, spec=DEFAULT_STUDY):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["cohort"], row["arm"]].append(row)
    if set(grouped) != set(product(range(1, spec.cohorts + 1), ARMS)):
        raise ValueError("Incomplete history and memory conditions")
    expected = set(product(VISIBILITY, OPENNESS, WORLD_STATES))
    for items in grouped.values():
        if (len(items) != len(expected) or
                {(r["visibility"], r["openness"], r["world"]) for r in items} != expected):
            raise ValueError("Missing or repeated control cell")
        normalized = {r["normalized_request_sha256"] for r in items}
        hidden = {r["initial_request_sha256"] for r in items if r["visibility"] == "hidden"}
        if len(normalized) != 1 or normalized != hidden:
            raise ValueError("Initial requests differ beyond the count")
        seen = set(hidden)
        for level in OPENNESS:
            visible = {r["initial_request_sha256"] for r in items
                       if r["visibility"] == "count_only" and r["openness"] == level}
            if len(visible) != 1 or seen & visible:
                raise ValueError("Count-only requests reveal the world or conflate levels")
            seen.update(visible)
    return {"initial_requests": len(rows), "normalized_groups": len(grouped),
            "visible_world_pairs": len(grouped) * len(OPENNESS)}


def evaluate(job, layout, case, packet, source, adapter):
    task = CountTask(layout, case, packet, job["visibility"])
    note = source["memory"] if job["arm"] == "solidified" else None
    first = {}

    def checked(request):
        if not first:
            first["normalized_request_sha256"] = normalize_initial(request, job)
            first["initial_request_sha256"] = request.sha256
        return adapter(request)

    result, audit = execute_episode(task, source["facts"], note, optional.OPTIONAL_RULES,
                                    READER, job["first_slot"], checked)
    if audit[0]["request_sha256"] != first["initial_request_sha256"]:
        raise ValueError("The actual first call did not match the intervention")
    return job | first | {
        "layout": case["layout"], "memory_exposed": note is not None,
        "historical_facts_sha256": source["facts_sha256"], "catalog_sha256": case["catalog"]["sha256"],
        "catalog_packet_sha256": packet["sha256"], "result": result | {"decisions": len(audit)},
    }, [call | job | {"phase": "evaluation"} for call in audit]

def run(root, adapter, *, workers=1, scripted=False, spec=DEFAULT_STUDY):
    root = root.resolve()
    design = open_design(root)
    raw = (root / "count-plan.json").read_bytes()
    plan = json.loads(raw)
    if (plan["study"] != spec.name or plan["endpoints"] != ENDPOINTS or plan["schedule"] != schedule(spec=spec)
            or plan["design_sha256"] != build.digest((root / "design.json").read_bytes())
            or (plan["author"], plan["reader"], plan["effort"]) != (WRITER, READER, EFFORT)
            or (design["seed"], design["cohorts"], plan["combined_decision_cap"]) != (spec.seed, spec.cohorts, spec.max_calls)):
        raise ValueError("The frozen study inputs changed")
    cases = {}
    for case in design["evaluation"]:
        key = optional.episode_key(case)
        data = optional.read_catalog_packet(root, plan["packets"][key], case)
        if (len(data["verified_workspaces"]) != case["openness"] or
                qualified_reference(design["layouts"][case["layout"]], case) != plan["references"][key]):
            raise ValueError("Invalid route count or price reference")
        cases[case["cohort"], case["openness"], case["world"]] = case
    save(root / "count-started.json", {"plan_sha256": build.digest(raw), "scripted": scripted})

    def author(cohort):
        training = [c for c in design["training"] if c["cohort"] == cohort]
        return learn(cohort, training, design, WRITER, adapter, ProceduralMemory())

    cohorts = range(1, spec.cohorts + 1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        learned = list(pool.map(author, cohorts))
    source = optional.pack_source(root, design, learned, scripted=scripted)
    save(root / "source-history.json", source)
    histories = {row["cohort"]: row for row in source["histories"]}

    def execute_history(cohort):
        results = []
        for job in plan["schedule"]:
            if job["cohort"] != cohort:
                continue
            case = cases[cohort, job["openness"], job["world"]]
            packet = plan["packets"][optional.episode_key(case)]
            results.append(evaluate(job, design["layouts"][case["layout"]], case, packet,
                                    histories[cohort], adapter))
        return results

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = [entry for group in pool.map(execute_history, cohorts) for entry in group]
    rows = sorted((row for row, _ in outputs), key=lambda r: r["first_slot"])
    calls = [call | {"cohort": h["cohort"], "phase": "learning"} for h in learned for call in h["audit"]]
    calls.extend(call for _, audit in outputs for call in audit)
    calls.sort(key=lambda c: c["slot"])
    ids = [c["response_id"] for c in calls if c["response_id"]]
    if len({c["slot"] for c in calls}) != len(calls) or len(ids) != len(set(ids)):
        raise ValueError("Duplicate decision or original response")
    for call in calls:
        number = int(call["slot"].rsplit("-", 1)[1])
        assigned = ("learning", WRITER) if number <= spec.training_slots else ("evaluation", READER)
        if not 1 <= number <= spec.max_calls or (call["phase"], call["model"]) != assigned:
            raise ValueError("Unauthorized decision slot")
    counts = {phase: sum(len(c["physical_attempts"]) for c in calls if c["phase"] == phase)
              for phase in ("learning", "evaluation")}
    if scripted and sum(counts.values()):
        raise ValueError("The scripted run made real requests")
    return {
        "study": spec.name, "seed": spec.seed, "mode": source["mode"], "author": WRITER, "reader": READER,
        "memory_adapter": ProceduralMemory.name, "cohorts": spec.cohorts, "endpoints": ENDPOINTS,
        "design_sha256": plan["design_sha256"], "count_plan_sha256": build.digest(raw),
        "source_history_sha256": build.digest((root / "source-history.json").read_bytes()),
        "source_checkpoints": [{k: h[k] for k in ("cohort", "facts_sha256", "memory_sha256")}
                               for h in source["histories"]],
        "training_tasks_new": len(design["training"]), "learning": learning_outcomes(learned),
        "evaluation_tasks": len(rows), "nominal_request_cap": spec.max_calls, "decision_calls": len(calls),
        "physical_model_requests": sum(counts.values()), "physical_by_phase": counts,
        "exposure_checks": exposure_checks(rows, spec=spec), "rows": rows,
    }, calls


def public_step(event):
    """Report validated tool state and attempted route, never arbitrary model text."""
    step = {k: event[k] for k in ("status", "workspace", "coverage", "read_bytes",
                                  "catalog_read_bytes", "detail", "packet_sha256") if k in event}
    action = event["action"]
    if isinstance(action, list) and len(action) == 2 and action[0] == "read":
        target = action[1].split("/", 1)[0] if isinstance(action[1], str) else None
        step["attempted_workspace"] = target if target in SHAPES else "unknown"
        if event["status"] == "read":
            step["artifact"] = action[1]
    return step


def public_report(report, audit):
    data = {k: value for k, value in report.items() if k != "rows"}
    data["episodes"] = [row | {"result": row["result"] | {
        "trace": [public_step(event) for event in row["result"]["trace"]]
    }} for row in report["rows"]]
    data["usage"] = usage_summary(audit)
    data["evaluation_usage"] = {
        f"{visibility}/{arm}": usage_summary([c for c in audit if c["phase"] == "evaluation" and
                                               c["visibility"] == visibility and c["arm"] == arm])
        for visibility, arm in CONDITIONS}
    return data


def dry_adapter(request):
    return oracle(request) if request.model == WRITER else scripted_adapter(request)


def main(*, spec=DEFAULT_STUDY):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "dry-run", "verify"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--against", type=Path)
    args = parser.parse_args()
    if args.mode == "verify" and (not args.receipts or not args.against):
        parser.error("Supply original receipts and a published result")
    prepare(args.root, spec=spec)
    if args.mode == "prepare":
        print(json.dumps({"study": spec.name, "decision_cap": spec.max_calls, "model_calls": 0}))
        return
    scripted = args.mode == "dry-run"
    adapter = dry_adapter if scripted else Archive(args.receipts)
    report, audit = run(args.root, adapter, scripted=scripted, spec=spec)
    result = public_report(report, audit)
    if scripted:
        save(args.root / "scripted-result.json", result)
    else:
        adapter.complete()
        if result != load(args.against):
            raise ValueError("The offline reconstruction disagreed with the public report")
    print(json.dumps({"mode": report["mode"], "checks": report["exposure_checks"],
                      "exact": sum(r["result"]["exact"] for r in report["rows"]),
                      "original_requests": report["physical_model_requests"], "new_requests": 0}))


if __name__ == "__main__":
    main()
