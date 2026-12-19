"""A price-matched intervention on whether a cheap route bypasses processing."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from random import Random

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .cross_model import execute, learn, prompt, save_same
from .native_requests import OUTPUT_CAP, TRANSFER_MODEL
from .native_tools import SOURCE, STUDY as INTERFACE, ToolRequest
from .runner import load, save
from .semantic_design import (
    CATALOG_FEE, CONTRACT, COUNTS, MAX_ACTIONS, OPERATION_FEE, WORLDS,
    make_case, make_layout, read_packet, records, write_packet,
)
from .semantic_task import SemanticTask

STUDY = "release-v7-matched-route"
SEED = 720147
COHORTS = 4
CALL_CAP = 412
SOURCE_CAP = 28
ARMS = ("facts", "procedure")
PRICE = 6144


def menu_case(root, layout, world, n, menu, inputs):
    """Use the same public alias and a single neutral release ID for both offers."""
    active = ["source"] if n == 1 else ["source", "desk", *(f"fallback-{k}" for k in range(1, n-1))]
    if n == 1 and menu != "source" or n > 1 and menu not in ("ready", "raw"):
        raise ValueError("Unexpected workspace menu")
    variant = layout["variants"][world]
    if n > 1:
        packet = variant["families"]["snapshot"]["snapshot/view"] if menu == "ready" else inputs
        desk = {"desk/input": packet}
    else:
        desk = {}
    case = {"layout": layout["name"], "cohort": layout["cohort"], "world": world,
            "openness": n, "menu": menu, "active": active, "contract": CONTRACT[world],
            "desk": desk, "target_sha256": variant["target_sha256"]}
    families = resolve(layout, case)["variants"][world]["families"]
    catalog = {"current_view_contract": CONTRACT[world], "verified_workspaces": [
        {"workspace": f, "kind": "materialized_view" if f == "desk" and menu == "ready" else "observations",
         "artifacts": [{"artifact": a, "coverage": d["coverage"], "bytes": d["file"]["bytes"]}
                       for a, d in families[f].items()]} for f in active]}
    path = f"catalogs/{layout['name']}-{world}-{n}-{menu}.gz"
    case["catalog"] = write_packet(root, path, catalog, CATALOG_FEE, compressed=True)
    return case


def resolve(layout, case):
    """Pass only the active menu into the graph and physical environment."""
    world = case["world"]
    variant = layout["variants"][world]
    choices = variant["families"] | {"desk": case["desk"]}
    active = {f: choices[f] for f in case["active"]}
    return layout | {"variants": {world: variant | {"families": active}}}


def build_plan(design):
    jobs = []
    for case in design["evaluation"]:
        readers = ("origin", "transfer") if case["openness"] == 1 else ("origin",)
        for arm, reader in product(ARMS, readers):
            jobs.append({k: case[k] for k in ("layout", "cohort", "world", "openness", "menu")} |
                        {"arm": arm, "reader_kind": reader, "source_model": SOURCE,
                         "reader_model": SOURCE if reader == "origin" else TRANSFER_MODEL})
    Random(SEED + 19).shuffle(jobs)
    for i, job in enumerate(jobs):
        job["first_slot"] = 1 + SOURCE_CAP + i * 3
    targets = {c["target_sha256"] for c in design["learning"] + design["evaluation"]}
    if len(jobs) != 128 or len(targets) != 16:
        raise ValueError("Assignment or distinct target count mismatch")
    return {"study": STUDY, "native_interface": INTERFACE, "seed": SEED, "cohorts": COHORTS,
            "learning_tasks": 8, "memory_writes": 4, "evaluation_tasks": 128,
            "source_decision_cap": SOURCE_CAP, "reader_decision_cap": 384, "total_decision_cap": CALL_CAP,
            "max_turns": 3, "max_actions": MAX_ACTIONS, "max_output_tokens": OUTPUT_CAP, "effort": "high",
            "source_models": [SOURCE], "transfer_model": TRANSFER_MODEL, "schedule": jobs,
            "design_sha256": digest(canonical(design) + b"\n"), "release_digests": sorted(targets)}


def prepare(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    layouts, learning, evaluation = {}, [], []
    for h in range(1, COHORTS + 1):
        for t in (1, 2):
            name = f"menu-learn-{h}-{t}"
            layout = make_layout(root, name, h, SEED + h*1000 + t, "learning")
            layouts[name] = layout
            learning.append(make_case(root, layout, "stable", 1))
        name = f"menu-heldout-{h}"
        seed = SEED + 100000 + h
        layout = make_layout(root, name, h, seed, "evaluation")
        layouts[name] = layout
        base, events = records(seed)
        file = write_packet(root, f"artifacts/{name}/input.json",
                            {"base": base, "events": events}, PRICE - OPERATION_FEE)
        inputs = {"coverage": ["base", "events"], "file": file}
        for world, n in product(WORLDS, COUNTS):
            for menu in (("source",) if n == 1 else ("ready", "raw")):
                evaluation.append(menu_case(root, layout, world, n, menu, inputs))
    design = {"study": STUDY, "seed": SEED, "cohorts": COHORTS,
              "layouts": layouts, "learning": learning, "evaluation": evaluation}
    plan = build_plan(design)
    save(root/"design.json", design)
    save(root/"cross-plan.json", plan)
    return plan


def key(row):
    return row["cohort"], row["world"], row["openness"], row["menu"]


def open_design(root):
    design, plan = load(root/"design.json"), load(root/"cross-plan.json")
    if design["study"] != STUDY or plan != build_plan(design):
        raise ValueError("Frozen matched-route plan differs")
    if len(set(map(key, design["evaluation"]))) != 56:
        raise ValueError("Missing matched case")
    for case in design["learning"] + design["evaluation"]:
        layout = design["layouts"][case["layout"]]
        if "menu" in case:
            layout = resolve(layout, case)
        catalog = read_packet(root, case["catalog"], compressed=True)
        if catalog["current_view_contract"] != case["contract"]:
            raise ValueError("Catalog mismatch")
        families = layout["variants"][case["world"]]["families"]
        for name in case["active"]:
            for entry in families[name].values():
                read_packet(root, entry["file"])
    return design, plan


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP:
        raise ValueError("Unregistered pilot")
    jobs = {f"formal-{slot:03d}": {"model": SOURCE, "cohort": (slot-1)//7 + 1,
                                    "phase": "learning" if slot % 7 else "memory"}
            for slot in range(1, SOURCE_CAP + 1)}
    for job in plan["schedule"]:
        model = SOURCE if job["reader_kind"] == "origin" else TRANSFER_MODEL
        if (job["reader_model"] != model or job["source_model"] != SOURCE
                or (model == TRANSFER_MODEL and job["openness"] != 1)):
            raise ValueError("Model outside authorized job")
        for i in range(3):
            jobs[f'formal-{job["first_slot"]+i:03d}'] = {"model": model, "cohort": job["cohort"],
                                                         "phase": "evaluation"}
    if set(jobs) != {f"formal-{n:03d}" for n in range(1, CALL_CAP + 1)}:
        raise ValueError("Overlapping or missing slots")
    return jobs


def exposure_checks(rows):
    wires, packets = defaultdict(list), defaultdict(list)
    for row in rows:
        group = row["cohort"], row["arm"], row["openness"]
        wires[group + (row["reader_kind"],)].append(row["initial_request_sha256"])
        packets[group].append(row["initial_content_sha256"])
    if (len(wires) != 40 or len(packets) != 32
            or any(len(values) != (2 if group[2] == 1 else 4) or len(set(values)) != 1
                   for group, values in wires.items())
            or any(len(values) != 4 or len(set(values)) != 1 for values in packets.values())):
        raise ValueError("Initial request leaks world or shortcut availability")
    return {"wire_groups": len(wires), "content_quads": len(packets)}


def run(root, adapter, *, workers=3, scripted=False):
    root = Path(root).resolve()
    design, plan = open_design(root)
    slots = allowed_slots(plan)
    cases = {key(c): c for c in design["evaluation"]}
    plan_sha = digest((root/"cross-plan.json").read_bytes())
    save_same(root/"cross-started.json", {"plan_sha256": plan_sha, "scripted": scripted})

    def train(h):
        # Use the exact v6 author protocol with fresh v7 physical learning tasks.
        history = learn(root, {"study": INTERFACE, "learning": design["learning"],
                               "layouts": design["layouts"]}, h, adapter)
        save_same(root/f"private-history-{h}.json", history)
        return history

    with ThreadPoolExecutor(max_workers=workers) as pool:
        histories = list(pool.map(train, range(1, COHORTS + 1)))
    sources = {h["cohort"]: h for h in histories}

    def arguments(j):
        case, history = cases[key(j)], sources[j["cohort"]]
        layout = resolve(design["layouts"][j["layout"]], case)
        note = history["memory"] if j["arm"] == "procedure" else None
        return layout, case, history, note

    initial = []
    for job in plan["schedule"]:
        layout, case, history, note = arguments(job)
        data = prompt(SemanticTask(root, layout, case), history["facts"], note, None, study=INTERFACE)
        req = ToolRequest(f'formal-{job["first_slot"]:03d}', job["reader_model"], data)
        initial.append(job | {"initial_request_sha256": req.sha256, "initial_content_sha256": req.content_sha256})
    checks = exposure_checks(initial)
    save_same(root/"source-exposure-qualified.json", checks | {"new_evaluation_model_calls": 0})

    def evaluate(j):
        layout, case, history, note = arguments(j)
        result, calls = execute(root, layout, case, history["facts"], note, j["reader_model"],
                                j["first_slot"], adapter, study=INTERFACE)
        entry = j | result | {"memory_exposed": note is not None, "memory_sha256": digest(canonical(note)),
                              "historical_facts_sha256": history["facts_sha256"]}
        save_same(root/f'episode-{j["first_slot"]:03d}.json', entry)
        return entry, [c | j | {"phase": "evaluation"} for c in calls]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(evaluate, plan["schedule"]))
    episodes = [e for e, _ in outputs]
    if exposure_checks(episodes) != checks:
        raise ValueError("Initial delivery mismatch")
    audit = sorted([c for h in histories for c in h["audit"]] + [c for _, calls in outputs for c in calls],
                   key=lambda c: c["slot"])
    ids = [c["response_id"] for c in audit if c["response_id"]]
    if len(set(ids)) != len(ids) or len({c["slot"] for c in audit}) != len(audit):
        raise ValueError("Duplicate decision")
    if any(any(c[k] != v for k, v in slots[c["slot"]].items()) for c in audit):
        raise ValueError("Wrong slot owner")
    physical = sum(len(c["physical_attempts"]) for c in audit)
    if len(episodes) != 128 or scripted and physical:
        raise ValueError("Assignment or offline boundary differs")
    return {"study": STUDY, "mode": "scripted" if scripted else "model", "cohorts": COHORTS,
            "plan_sha256": plan_sha, "design_sha256": plan["design_sha256"], "learning_tasks": 8,
            "memory_writes": 4, "evaluation_tasks": len(episodes), "decision_ceiling": CALL_CAP,
            "decision_calls": len(audit), "physical_model_requests": physical, "exposure_checks": checks,
            "histories": histories, "episodes": episodes, "usage": usage_summary(audit),
            "usage_by_phase": {p: usage_summary([c for c in audit if c["phase"] == p])
                               for p in ("learning", "memory", "evaluation")}}, audit
