"""Prospective catalog study. One common decision, up to two turns per branch."""
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .competitive_design import identity
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .repetition_design import verify_case
from .runner import load, save
from .semantic_design import MAX_ACTIONS, MAX_TURNS, WORLDS
from .strategy_lab import MINIMUM, build, offers

STUDY = "release-v11-catalog"
SEED = 1153043
COHORTS = 16
LEVELS = (1, 2, 3, 4)
EVALUATIONS = COHORTS * len(WORLDS) * len(LEVELS)
SOURCE_CAP = 7 * COHORTS
ARMS = ("prefix", "facts", "procedure", "facts", "procedure")
WIDTH = len(ARMS)
CALL_CAP = SOURCE_CAP + WIDTH * EVALUATIONS


def conditions():
    """Twice through a random permutation of anchor addresses, independent record sets."""
    rng = Random(SEED)
    anchors = list(range(8))
    for block in range(2):
        rng.shuffle(anchors)
        for index, anchor in enumerate(anchors):
            h = 8 * block + index + 1
            start = SEED + 1000 * h
            menu = next(s for s in range(start, start + 1000)
                        if offers(s, "fixed", 1)[anchor] == ("materialize", MINIMUM))
            held = [(3, world, level) for world, level in product(WORLDS, LEVELS)]
            for release, world, level in [(1, "stable", 1), (2, "stable", 1), *held]:
                yield {"cohort": h, "release": release, "layout": f"release-{h}-{release}",
                       "phase": "learning" if release < 3 else "evaluation", "world": world,
                       "level": level, "panel": "fixed", "anchor": f"w{anchor}",
                       "folder": f"h{h}-{release}-{world}-{level}", "menu_seed": menu,
                       "records_seed": SEED + 3000000 + 10 * h + release}


def make_plan(design):
    jobs = [{k: c[k] for k in ("cohort", "layout", "world", "panel", "level")}
            for c in design["evaluation"]]
    Random(SEED + 19).shuffle(jobs)
    order = Random(SEED + 31)
    for i, job in enumerate(jobs):
        job.update(first_slot=SOURCE_CAP + 1 + WIDTH * i, reader_model=SOURCE, reader_kind="origin",
                   source_model=SOURCE, probe="natural", note_first=bool(order.getrandbits(1)))
    targets = {c["target_sha256"] for c in design["learning"] + design["evaluation"]}
    if (len(jobs) != EVALUATIONS or len(set(map(identity, jobs))) != EVALUATIONS
            or len(targets) != 4 * COHORTS):
        raise ValueError("Assignment or independent target count differs")
    return {"study": STUDY, "seed": SEED, "cohorts": COHORTS, "source_models": [SOURCE],
            "learning_tasks": 2 * COHORTS, "memory_writes": COHORTS, "evaluation_tasks": EVALUATIONS,
            "total_decision_cap": CALL_CAP, "source_decision_cap": SOURCE_CAP,
            "reader_decision_cap": WIDTH * EVALUATIONS, "max_actions": MAX_ACTIONS,
            "max_turns": MAX_TURNS, "google_max_output_tokens": OUTPUT_CAP, "effort": "high",
            "design_sha256": digest(canonical(design) + b"\n"), "schedule": jobs,
            "release_digests": sorted(targets)}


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


def open_design(root):
    design, plan = load(root / "design.json"), load(root / "cross-plan.json")
    if (design["study"] != STUDY or design["seed"] != SEED or plan != make_plan(design)
            or plan["total_decision_cap"] != 752 or plan["max_turns"] != 3):
        raise ValueError("Design or schedule mismatch")
    matched = {}
    for phase in ("learning", "evaluation"):
        expected = (c for c in conditions() if c["phase"] == phase)
        for c, assigned in zip(design[phase], expected, strict=True):
            if any(c[k] != v for k, v in assigned.items()):
                raise ValueError("Unregistered assignment")
            verify_case(root, c)
            if phase == "evaluation":
                k = c["cohort"], c["level"]
                if matched.setdefault(k, c["families"]) != c["families"]:
                    raise ValueError("Different paired input files")
    return design, plan


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP:
        raise ValueError("Unexpected call budget")
    slots = {f"formal-{s:04d}": {"model": SOURCE, "cohort": (s - 1) // 7 + 1,
                                 "phase": "learning" if s % 7 else "memory"}
             for s in range(1, SOURCE_CAP + 1)}
    for i, job in enumerate(plan["schedule"]):
        if (job["reader_model"] != SOURCE or job["probe"] != "natural"
                or job["first_slot"] != SOURCE_CAP + 1 + i * WIDTH):
            raise ValueError("Unregistered reader")
        for offset, arm in enumerate(ARMS):
            slot = f'formal-{job["first_slot"] + offset:04d}'
            if slot in slots:
                raise ValueError("Duplicate decision")
            slots[slot] = {"model": SOURCE, "cohort": job["cohort"], "phase": "evaluation", "arm": arm}
    if set(slots) != {f"formal-{s:04d}" for s in range(1, CALL_CAP + 1)}:
        raise ValueError("Missing or excess decisions")
    return slots
