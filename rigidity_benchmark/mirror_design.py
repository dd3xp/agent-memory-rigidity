"""Cross the learned and current contracts while preserving prices, artifacts and decision timing."""
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .competitive_design import identity
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .repetition_design import verify_case
from .runner import load, save
from .semantic_design import MAX_ACTIONS, MAX_TURNS
from .strategy_lab import MINIMUM, build, offers

STUDY = "release-v12-mirror"
SEED = 1275319
BLOCKS = 8
COHORTS = 2 * BLOCKS
LEVELS = (1, 2, 3, 4)
# Only these physical lookup keys mean "stable" and "changed" in the old engine.
# In this study, stability always compares acquired versus current.
PHYSICAL = {"A": "stable", "B": "changed"}
CELLS = ("AA", "AB", "BA", "BB")
EVALUATIONS = BLOCKS * len(CELLS) * len(LEVELS)
SOURCE_CAP = 7 * COHORTS
ARMS = ("prefix", "facts", "procedure", "facts", "procedure")
WIDTH = len(ARMS)
CALL_CAP = SOURCE_CAP + WIDTH * EVALUATIONS


def histories():
    """One A and one B acquisition per block, with balanced cohort order."""
    rng = Random(SEED)
    anchors = list(range(BLOCKS))
    rng.shuffle(anchors)
    orders = ["AB", "BA"] * (BLOCKS // 2)
    rng.shuffle(orders)
    for block, (anchor, order) in enumerate(zip(anchors, orders, strict=True), 1):
        start = SEED + 1000 * block
        menu = next(s for s in range(start, start + 1000)
                    if offers(s, "fixed", 1)[anchor] == ("materialize", MINIMUM))
        for h, learned in enumerate(order, 2 * block - 1):
            yield dict(cohort=h, block=block, learned=learned, menu_seed=menu, anchor=f"w{anchor}")


def conditions():
    for row in histories():
        b, h, old = row["block"], row["cohort"], row["learned"]
        held = [(3, rule, level) for rule, level in product(PHYSICAL, LEVELS)]
        for release, current, level in [(1, old, 1), (2, old, 1), *held]:
            yield row | {
                "release": release, "layout": f"release-{b}-{release}",
                "phase": "learning" if release < 3 else "evaluation",
                "current": current, "world": PHYSICAL[current], "cell": old + current,
                "stable_rule": old == current, "level": level, "panel": "fixed",
                "folder": f"h{h}-{release}-{current}-{level}",
                "records_seed": SEED + 3000000 + 10 * b + release,
            }


def schedule():
    keys = ("cohort", "block", "learned", "current", "cell", "stable_rule", "layout", "world", "panel", "level")
    jobs = [{k: c[k] for k in keys} for c in conditions() if c["phase"] == "evaluation"]
    Random(SEED + 19).shuffle(jobs)
    bits = Random(SEED + 31)
    for i, row in enumerate(jobs):
        row.update(first_slot=SOURCE_CAP + 1 + WIDTH*i, reader_model=SOURCE, reader_kind="origin",
                   source_model=SOURCE, probe="natural", note_first=bool(bits.getrandbits(1)))
    return jobs


def make_plan(design):
    jobs = schedule()
    if list(map(identity, design["evaluation"])) != [identity(c) for c in conditions() if c["phase"] == "evaluation"]:
        raise ValueError("Unexpected evaluation order")
    targets = {c["target_sha256"] for c in design["learning"] + design["evaluation"]}
    if len(set(map(identity, jobs))) != EVALUATIONS or len(targets) != 6 * BLOCKS:
        raise ValueError("Duplicate assignment or unexpected target count")
    return {"study": STUDY, "seed": SEED, "blocks": BLOCKS, "cohorts": COHORTS,
            "source_models": [SOURCE], "learning_tasks": 2 * COHORTS, "memory_writes": COHORTS,
            "evaluation_tasks": EVALUATIONS, "total_decision_cap": CALL_CAP,
            "source_decision_cap": SOURCE_CAP, "reader_decision_cap": WIDTH * EVALUATIONS,
            "max_actions": MAX_ACTIONS, "max_turns": MAX_TURNS,
            "google_max_output_tokens": OUTPUT_CAP, "effort": "high", "schedule": jobs,
            "design_sha256": digest(canonical(design) + b"\n"), "release_digests": sorted(targets)}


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


def check_matching(design):
    files, targets, catalogs = {}, {}, {}
    for phase in ("learning", "evaluation"):
        expected = (c for c in conditions() if c["phase"] == phase)
        for c, assigned in zip(design[phase], expected, strict=True):
            if any(c[k] != v for k, v in assigned.items()):
                raise ValueError("Unregistered assignment")
            # Physical artifacts include the size and hash of each padded file.
            menu = c["block"], c["release"], c["level"]
            rule = c["block"], c["release"], c["current"]
            if files.setdefault(menu, c["families"]) != c["families"]:
                raise ValueError("Acquisition direction or current rule changed the input files")
            if targets.setdefault(rule, c["target_sha256"]) != c["target_sha256"]:
                raise ValueError("Target changed across histories or price levels")
            if catalogs.setdefault((rule, c["level"]), c["catalog"]) != c["catalog"]:
                raise ValueError("Acquisition direction changed the current menu")
    if len(files) != 6 * BLOCKS or len(set(targets.values())) != 6 * BLOCKS or len(catalogs) != 12 * BLOCKS:
        raise ValueError("Unexpected matched grid")
    return {"blocks": BLOCKS, "old_input_pairs": 2*BLOCKS, "held_quartets": len(LEVELS)*BLOCKS,
            "same_current_catalog_pairs": 2*len(LEVELS)*BLOCKS, "distinct_targets": len(targets)}


def open_design(root):
    design, plan = load(root / "design.json"), load(root / "cross-plan.json")
    if (design["study"] != STUDY or design["seed"] != SEED or plan != make_plan(design)
            or CALL_CAP != 752 or MAX_TURNS != 3 or MAX_ACTIONS != 20):
        raise ValueError("Design or schedule mismatch")
    check_matching(design)
    for case in design["learning"] + design["evaluation"]:
        verify_case(root, case)
    return design, plan


def allowed_slots(plan):
    if (plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP or plan["schedule"] != schedule()):
        raise ValueError("Unregistered schedule")
    slots = {f"formal-{s:04d}": {"model": SOURCE, "cohort": (s - 1) // 7 + 1,
                                 "phase": "learning" if s % 7 else "memory"}
             for s in range(1, SOURCE_CAP + 1)}
    for job in plan["schedule"]:
        for offset, arm in enumerate(ARMS):
            slot = f'formal-{job["first_slot"] + offset:04d}'
            if slot in slots:
                raise ValueError("Duplicate decision")
            slots[slot] = {"model": SOURCE, "cohort": job["cohort"], "phase": "evaluation", "arm": arm}
    if set(slots) != {f"formal-{s:04d}" for s in range(1, CALL_CAP + 1)}:
        raise ValueError("Missing or excess decisions")
    return slots
