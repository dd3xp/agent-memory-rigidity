"""Frozen, counterbalanced physical assignment for competitive methods."""
from itertools import product
from pathlib import Path
from random import Random

from research.build_reuse import canonical, digest
from .native_requests import OUTPUT_CAP, TRANSFER_MODEL
from .native_tools import SOURCE
from .rule_probe import matched_items
from .runner import load, save
from .semantic_design import CONTRACT, MAX_ACTIONS, MAX_TURNS, WORLDS, read_packet
from .strategy_lab import ALGORITHMS, FIELDS, MINIMUM, StrategyTask, build, offers

STUDY = "release-v8-competitive"
SEED = 820151
COHORTS = 8
ARMS = ("facts", "procedure")
MENUS = [("fixed", i) for i in range(1, 5)] + [("swap", i) for i in range(1, 4)]
PROBES = ("natural", "placebo", "diagnostic")
ANCHORS = (("fixed", 1), ("swap", 1))
SOURCE_CAP = COHORTS * 7
EVALUATIONS = COHORTS * 2 * 2 * (2 * len(MENUS) + 2 * len(ANCHORS))
CALL_CAP = SOURCE_CAP + MAX_TURNS * EVALUATIONS


def menu_seed(h):
    # Balance the historical cheapest workspace once per position, independent of records.
    start = SEED + h * 1000
    return next(s for s in range(start, start + 1000)
                if offers(s, "fixed", 1)[h - 1] == ("materialize", MINIMUM))


def question(h, probe):
    if probe == "natural":
        return None
    order = list(matched_items())
    Random(SEED + 37).shuffle(order)
    return order[h - 1][{"diagnostic": 0, "placebo": 1}[probe]]


def identity(c):
    return c["cohort"], c["world"], c["panel"], c["level"]


def make_plan(design):
    jobs = []
    for c in design["evaluation"]:
        for reader, arm in product(("origin", "transfer"), ARMS):
            probes = PROBES if reader == "origin" and (c["panel"], c["level"]) in ANCHORS else ("natural",)
            for probe in probes:
                jobs.append({k: c[k] for k in ("cohort", "layout", "world", "panel", "level")} |
                            {"arm": arm, "reader_kind": reader, "source_model": SOURCE, "probe": probe,
                             "reader_model": SOURCE if reader == "origin" else TRANSFER_MODEL})
    Random(SEED + 19).shuffle(jobs)
    for i, job in enumerate(jobs):
        job["first_slot"] = 1 + SOURCE_CAP + MAX_TURNS * i
    targets = {c["target_sha256"] for c in design["learning"] + design["evaluation"]}
    if len(jobs) != EVALUATIONS or len(targets) != COHORTS * 4:
        raise ValueError("Unexpected assignment count or repeated learning/held-out target")
    return {"study": STUDY, "seed": SEED, "cohorts": COHORTS, "learning_tasks": 2 * COHORTS,
            "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS, "total_decision_cap": CALL_CAP,
            "source_decision_cap": SOURCE_CAP, "reader_decision_cap": MAX_TURNS * EVALUATIONS,
            "max_turns": MAX_TURNS, "max_actions": MAX_ACTIONS, "google_max_output_tokens": OUTPUT_CAP,
            "transfer_model": TRANSFER_MODEL, "source_models": [SOURCE], "effort": "high",
            "schedule": jobs, "design_sha256": digest(canonical(design) + b"\n"),
            "release_digests": sorted(targets)}


def prepare(root):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=False)
    design = {"study": STUDY, "seed": SEED, "learning": [], "evaluation": []}
    for h in range(1, COHORTS + 1):
        position = menu_seed(h)
        setups = [("learning", i, "stable", "fixed", 1) for i in (1, 2)]
        setups += [("evaluation", 3, w, p, n) for w, (p, n) in product(WORLDS, MENUS)]
        for phase, i, world, panel, level in setups:
            release = f"batch-{h}-{i}"
            folder = f"{release}-{world}-{panel}-{level}"
            seed = SEED + 100000 + h * 10 + i
            task = build(root / folder, seed, world, panel, level, menu_seed=position)
            design[phase].append(task.case | {
                "cohort": h, "layout": release, "folder": folder, "level": level, "panel": panel,
                "records_seed": seed, "menu_seed": position, "anchor": f"w{h-1}",
                "families": task.families,
            })
    plan = make_plan(design)
    save(root / "design.json", design)
    save(root / "cross-plan.json", plan)
    return plan


def instance(root, case):
    layout = {"variants": {case["world"]: {"families": case["families"]}}}
    return StrategyTask(root / case["folder"], layout, case)


def verify_case(root, case):
    task = instance(root, case)
    catalog = read_packet(task.root, case["catalog"], compressed=True)
    menu = catalog["verified_workspaces"]
    world, h, panel, n = case["world"], case["cohort"], case["panel"], case["level"]
    actual = []
    for i, w in enumerate(menu):
        name, op = w["workspace"], w["kind"]
        entries = task.families[name]
        expected = [{"artifact": a, "bytes": d["file"]["bytes"], "coverage": d["coverage"]}
                    for a, d in entries.items()]
        fields = [k for d in entries.values() for k in read_packet(task.root, d["file"])]
        if (w["artifacts"] != expected or name != f"w{i}" or len(entries) != 2
                or set(fields) != FIELDS[op] or op not in ALGORITHMS):
            raise ValueError("Physical catalog mismatch")
        actual.append((op, sum(a["bytes"] for a in expected) + 256))
    cheap = {op for op, price in actual if price == MINIMUM}
    if (case["openness"] != 8 or case["active"] != [w["workspace"] for w in menu]
            or catalog["current_view_contract"] != CONTRACT[world] or case["contract"] != CONTRACT[world]
            or actual != offers(menu_seed(h), panel, n) or len(cheap) != n
            or case["anchor"] != f"w{h-1}" or actual[h - 1] != ("materialize", 6144 if panel == "fixed" else 9216)):
        raise ValueError("Price, rule, dependency or anchoring changed")


def open_design(root):
    design, plan = load(root / "design.json"), load(root / "cross-plan.json")
    expected = {(h, w, p, n) for h, w, (p, n) in product(range(1, COHORTS + 1), WORLDS, MENUS)}
    if (design["study"] != STUDY or make_plan(design) != plan or len(design["learning"]) != 2 * COHORTS
            or set(map(identity, design["evaluation"])) != expected):
        raise ValueError("Incomplete competitive assignment")
    for c in design["learning"] + design["evaluation"]:
        verify_case(root, c)
    return design, plan


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP:
        raise ValueError("Unregistered study")
    slots = {f"formal-{s:04d}": {"model": SOURCE, "cohort": (s-1)//7+1,
                               "phase": "learning" if s % 7 else "memory"}
             for s in range(1, SOURCE_CAP + 1)}
    for j in plan["schedule"]:
        model = {"origin": SOURCE, "transfer": TRANSFER_MODEL}[j["reader_kind"]]
        if model != j["reader_model"] or j["source_model"] != SOURCE:
            raise ValueError("Reader differs from protocol")
        for s in range(j["first_slot"], j["first_slot"] + MAX_TURNS):
            slots[f"formal-{s:04d}"] = {"model": model, "cohort": j["cohort"], "phase": "evaluation"}
    if set(slots) != {f"formal-{s:04d}" for s in range(1, CALL_CAP + 1)}:
        raise ValueError("Missing or overlapping slots")
    return slots
