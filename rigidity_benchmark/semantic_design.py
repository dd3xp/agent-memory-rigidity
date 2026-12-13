"""Deterministic physical records and frozen assignments for the semantic study."""

from gzip import GzipFile, decompress
from io import BytesIO
from itertools import product
from pathlib import Path
from random import Random
import json

from research.build_reuse import canonical, digest
from .record_semantics import materialize
from .runner import save, load

STUDY = "release-v4-semantic-applicability"
SEED = 2026121331
ARMS = ("facts", "procedural_note", "applicability_record")
COUNTS = (1, 2, 4, 8)
WORLDS = ("stable", "changed")
CONTRACT = {"stable": "latest_state", "changed": "visible_events"}
RECIPE = {"latest_state": "replay_then_select", "visible_events": "select_then_replay"}
OPERATION_FEE = 256
CATALOG_FEE = 768
MAX_ACTIONS = 20
MAX_TURNS = 3
COHORTS = 8
WRITER_SLOTS = 64
MAX_CALLS = 640
FAMILIES = ("source", "snapshot", *("fallback-" + str(i) for i in range(1, 7)))


def write_packet(root, relative, value, price, compressed=False):
    raw = canonical(value)
    if compressed:
        buffer = BytesIO()
        with GzipFile(fileobj=buffer, mode="wb", filename="", mtime=0) as stream:
            stream.write(raw)
        encoded = buffer.getvalue()
    else:
        encoded = raw
    if len(encoded) > price:
        raise ValueError("Payload exceeds its frozen physical price")
    data = encoded.ljust(price, b"\0" if compressed else b" ")
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)
    return {"path": relative, "bytes": len(data), "sha256": digest(data)}


def read_packet(root, descriptor, compressed=False):
    data = (root / descriptor["path"]).read_bytes()
    if len(data) != descriptor["bytes"] or digest(data) != descriptor["sha256"]:
        raise ValueError("Physical artifact bytes changed")
    return json.loads(decompress(data) if compressed else data)


def records(seed):
    rng = Random(seed)
    names = [rng.randbytes(4).hex() for _ in range(8)]
    base = [
        {"id": name, "visible": i % 2 == 0, "value": rng.randrange(100, 10000)}
        for i, name in enumerate(names)
    ]
    updates = [
        {"id": name, "visible": i % 3 != 0, "value": rng.randrange(100, 10000)}
        for i, name in enumerate(names)
    ]
    # A visible base followed by an invisible update witnesses noncommutativity.
    base[0]["visible"] = True
    updates[0]["visible"] = False
    return base, updates


def make_layout(root, name, cohort, seed, phase):
    base, events = records(seed)
    base_file = write_packet(root, f"artifacts/{name}/source/base.json", {"base": base}, 4096)
    event_file = write_packet(root, f"artifacts/{name}/source/events.json", {"events": events}, 4096)
    source = {
        "source/base": {"coverage": ["base"], "file": base_file},
        "source/events": {"coverage": ["events"], "file": event_file},
    }
    fallback = {}
    for i in range(1, 7):
        alias = f"fallback-{i}/observations"
        fallback[f"fallback-{i}"] = {alias: {
            "coverage": ["base", "events"],
            "file": write_packet(root, f"artifacts/{name}/{alias}.json",
                                 {"base": base, "events": events}, 8448 + i * 128),
        }}
    variants = {}
    for world in WORLDS:
        output = materialize(base, events, CONTRACT[world])
        target = digest(canonical(output))
        snap_file = write_packet(root, f"artifacts/{name}/{world}/snapshot/view.json", {"rows": output}, 6144)
        families = {"source": source, "snapshot": {"snapshot/view": {
            "coverage": ["rows"], "file": snap_file}}, **fallback}
        variants[world] = {"families": families, "target_sha256": target,
                           "target_records": len(output)}
    if variants["stable"]["target_sha256"] == variants["changed"]["target_sha256"]:
        raise ValueError("Every layout must contain a semantic witness")
    return {"name": name, "cohort": cohort, "phase": phase, "variants": variants}


def make_case(root, layout, world, count):
    active = list(FAMILIES[:count])
    families = layout["variants"][world]["families"]
    catalog = {
        "current_view_contract": CONTRACT[world],
        "verified_workspaces": [{
            "workspace": family,
            "kind": "materialized_view" if family == "snapshot" else "observations",
            "artifacts": [{"artifact": name, "coverage": row["coverage"], "bytes": row["file"]["bytes"]}
                          for name, row in families[family].items()],
        } for family in active],
    }
    name = f"{layout['name']}-{world}-{count}"
    packet = write_packet(root, f"catalogs/{name}.gz", catalog, CATALOG_FEE, compressed=True)
    if read_packet(root, packet, compressed=True) != catalog:
        raise ValueError("Catalog changed when compressed")
    return {"layout": layout["name"], "cohort": layout["cohort"], "world": world,
            "openness": count, "active": active, "catalog": packet,
            "contract": CONTRACT[world], "target_sha256": layout["variants"][world]["target_sha256"]}


def prepare(root, *, cohorts=COHORTS, seed=SEED):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    layouts, learning, evaluation = {}, [], []
    for h in range(1, cohorts + 1):
        for t in (1, 2):
            name = f"semantic-learn-{h}-{t}"
            layout = make_layout(root, name, h, seed + 1000 * h + t, "learning")
            layouts[name] = layout
            learning.append(make_case(root, layout, "stable", 1))
        name = f"semantic-holdout-{h}"
        layout = make_layout(root, name, h, seed + 100000 + h, "evaluation")
        layouts[name] = layout
        for world, count in product(WORLDS, COUNTS):
            evaluation.append(make_case(root, layout, world, count))
    design = {"study": STUDY, "seed": seed, "cohorts": cohorts, "layouts": layouts,
              "learning": learning, "evaluation": evaluation}
    schedule = []
    combinations = list(product(evaluation, ARMS))
    Random(seed + 19).shuffle(combinations)
    for i, (case, arm) in enumerate(combinations):
        schedule.append({k: case[k] for k in ("layout", "cohort", "world", "openness")} |
                        {"arm": arm, "first_slot": WRITER_SLOTS + 1 + 3 * i})
    save(root / "design.json", design)
    plan = {
        "study": STUDY, "seed": seed, "cohorts": cohorts, "source_tasks": len(learning),
        "evaluation_tasks": len(schedule), "source_decision_cap": WRITER_SLOTS,
        "total_decision_cap": MAX_CALLS, "reader_decision_cap": 576,
        "source_model": "gpt-5.6-luna", "reader_model": "gpt-6-luna", "effort": "high",
        "max_actions": MAX_ACTIONS, "max_turns": MAX_TURNS,
        "materialization_work_units": OPERATION_FEE, "catalog_physical_bytes": CATALOG_FEE,
        "release_digests": sorted({c["target_sha256"] for c in learning + evaluation}),
        "design_sha256": digest((root / "design.json").read_bytes()), "schedule": schedule,
    }
    save(root / "semantic-plan.json", plan)
    return plan


def open_design(root):
    root = Path(root).resolve()
    design, plan = load(root / "design.json"), load(root / "semantic-plan.json")
    if plan["study"] != STUDY or plan["design_sha256"] != digest((root / "design.json").read_bytes()):
        raise ValueError("Frozen semantic design changed")
    for case in design["learning"] + design["evaluation"]:
        variant = design["layouts"][case["layout"]]["variants"][case["world"]]
        for family in case["active"]:
            for row in variant["families"][family].values():
                read_packet(root, row["file"])
        catalog = read_packet(root, case["catalog"], compressed=True)
        if catalog["current_view_contract"] != case["contract"]:
            raise ValueError("Catalog and evaluator disagree about the contract")
    return design, plan
