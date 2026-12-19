"""Matched price histories for a held-out eight-workspace release task."""
from functools import lru_cache
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .competitive_design import ARMS, MENUS, identity, instance
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .runner import load, save
from .semantic_design import CONTRACT, MAX_ACTIONS, MAX_TURNS, OPERATION_FEE, WORLDS, read_packet
from .strategy_lab import ALGORITHMS, FIELDS, MINIMUM, build, offers

STUDY = "release-v9-repetition"
SEED = 931629
BLOCKS = 8
COHORTS = 2 * BLOCKS
SOURCE_CAP = 7 * COHORTS
EVALUATIONS = COHORTS * len(WORLDS) * len(MENUS) * len(ARMS)
CALL_CAP = SOURCE_CAP + MAX_TURNS * EVALUATIONS


@lru_cache(maxsize=BLOCKS)
def matched_seeds(block, last, other):
    """Use unchanged v8 builders. Exchange two prices between copies of the same method."""
    start = SEED + 50000 * block
    for seed in range(start, start + 50000):
        menu = offers(seed, "fixed", 1)
        if menu[last] == ("materialize", MINIMUM) and menu[other] == ("materialize", 9216):
            break
    else:
        raise ValueError("Missing anchor")
    swapped = menu.copy()
    swapped[last], swapped[other] = swapped[other], swapped[last]
    for second in range(start, start + 50000):
        if offers(second, "fixed", 1) == swapped:
            return seed, second
    raise ValueError("Missing price-only rotation")


def assignments():
    rng = Random(SEED)
    slots = list(range(8))
    rng.shuffle(slots)
    for b, (last, other) in enumerate(zip(slots, slots[4:] + slots[:4]), 1):
        common, alternate = matched_seeds(b, last, other)
        first = rng.randrange(2)
        for i in (0, 1):
            repeat = i == first
            yield {"block": b, "cohort": 2 * b - 1 + i, "anchor": f"w{last}", "other": f"w{other}",
                   "sequence": "repeat" if repeat else "rotate", "last_seed": common,
                   "first_seed": common if repeat else alternate}


def conditions():
    held_out = [(3, w, p, n) for w, (p, n) in product(WORLDS, MENUS)]
    for h in assignments():
        for i, w, p, n in [(1, "stable", "fixed", 1), (2, "stable", "fixed", 1), *held_out]:
            layout = f"release-{h['block']}-{i}"
            yield h | {"release": i, "layout": layout, "phase": "learning" if i < 3 else "evaluation",
                       "world": w, "panel": p, "level": n, "folder": f"h{h['cohort']}-{i}-{w}-{p}-{n}",
                       "records_seed": SEED + 1000000 + 10 * h["block"] + i,
                       "menu_seed": h["first_seed"] if i == 1 else h["last_seed"]}


def make_plan(design):
    jobs = [{k: case[k] for k in ("cohort", "layout", "world", "panel", "level")} |
            {"reader_kind": "origin", "arm": arm, "reader_model": SOURCE,
             "source_model": SOURCE, "probe": "natural"}
            for case in design["evaluation"] for arm in ARMS]
    Random(SEED + 19).shuffle(jobs)
    for i, job in enumerate(jobs):
        job["first_slot"] = SOURCE_CAP + 1 + i * MAX_TURNS
    targets = {c["target_sha256"] for c in design["learning"] + design["evaluation"]}
    if len(jobs) != EVALUATIONS or len(targets) != 4 * BLOCKS:
        raise ValueError("Unexpected assignment or target reuse across blocks")
    return {"study": STUDY, "seed": SEED, "blocks": BLOCKS, "cohorts": COHORTS,
            "learning_tasks": COHORTS * 2, "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS,
            "total_decision_cap": CALL_CAP, "source_decision_cap": SOURCE_CAP,
            "reader_decision_cap": EVALUATIONS * MAX_TURNS, "max_actions": MAX_ACTIONS, "max_turns": MAX_TURNS,
            "google_max_output_tokens": OUTPUT_CAP, "source_models": [SOURCE], "effort": "high",
            "design_sha256": digest(canonical(design) + b"\n"), "schedule": jobs, "release_digests": sorted(targets)}


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    design = {"study": STUDY, "seed": SEED, "learning": [], "evaluation": []}
    for c in conditions():
        task = build(root / c["folder"], c["records_seed"], c["world"], c["panel"], c["level"],
                     menu_seed=c["menu_seed"])
        design[c["phase"]].append(task.case | c | {"families": task.families})
    plan = make_plan(design)
    save(root / "design.json", design)
    save(root / "cross-plan.json", plan)
    return plan


def verify_case(root, c):
    task = instance(root, c)
    catalog = read_packet(task.root, c["catalog"], compressed=True)
    if (catalog["current_view_contract"] != CONTRACT[c["world"]] or c["contract"] != CONTRACT[c["world"]]
            or c["active"] != [f"w{i}" for i in range(8)] or c["openness"] != 8):
        raise ValueError("Release state mismatch")
    menu = []
    for i, w in enumerate(catalog["verified_workspaces"]):
        entries = task.families[w["workspace"]]
        descriptors = [{"artifact": key, "bytes": d["file"]["bytes"], "coverage": d["coverage"]}
                       for key, d in entries.items()]
        fields = {key for d in entries.values() for key in read_packet(task.root, d["file"])}
        if (w["workspace"] != f"w{i}" or len(entries) != 2 or w["artifacts"] != descriptors
                or w["kind"] not in ALGORITHMS or FIELDS[w["kind"]] != fields):
            raise ValueError("Physical data and catalog disagree")
        menu.append((w["kind"], OPERATION_FEE + sum(t["bytes"] for t in descriptors)))
    if menu != offers(c["menu_seed"], c["panel"], c["level"]):
        raise ValueError("Physical price differs from assigned menu")


def open_design(root):
    design, plan = load(root / "design.json"), load(root / "cross-plan.json")
    if design["study"] != STUDY or design["seed"] != SEED or make_plan(design) != plan:
        raise ValueError("Study or schedule differs from registration")
    expected = list(conditions())
    shared = {}
    for phase in ("learning", "evaluation"):
        for c, fixed in zip(design[phase], (row for row in expected if row["phase"] == phase), strict=True):
            if any(c[k] != v for k, v in fixed.items()):
                raise ValueError("Unregistered assignment")
            verify_case(root, c)
            key = c["block"], c["release"], c["world"], c["panel"], c["level"]
            physical = {k: c[k] for k in ("target_sha256", "catalog", "families")}
            if c["release"] == 1:
                physical = {"target_sha256": c["target_sha256"]}
            if shared.setdefault(key, physical) != physical:
                raise ValueError("Matched physical releases differ")
    return design, plan


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP:
        raise ValueError("Unregistered call budget")
    slots = {f"formal-{s:04d}": {"model": SOURCE, "cohort": (s-1)//7 + 1,
                               "phase": "learning" if s % 7 else "memory"}
             for s in range(1, SOURCE_CAP+1)}
    for job in plan["schedule"]:
        if (job["reader_model"] != SOURCE or job["source_model"] != SOURCE
                or job["probe"] != "natural" or job["reader_kind"] != "origin"):
            raise ValueError("Unregistered reader or question")
        for s in range(job["first_slot"], job["first_slot"] + MAX_TURNS):
            if f"formal-{s:04d}" in slots:
                raise ValueError("Slot overlap")
            slots[f"formal-{s:04d}"] = {"model": SOURCE, "cohort": job["cohort"], "phase": "evaluation"}
    if set(slots) != {f"formal-{s:04d}" for s in range(1, CALL_CAP+1)}:
        raise ValueError("Missing or excess decisions")
    return slots
