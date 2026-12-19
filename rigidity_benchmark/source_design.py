"""Fresh held-out records with crossed memory carriers from the entire v12 bank."""
from itertools import product
from random import Random

from research.build_reuse import canonical, digest
from .mirror_design import BLOCKS, COHORTS, LEVELS, PHYSICAL, histories
from .native_requests import OUTPUT_CAP
from .native_tools import SOURCE
from .repetition_design import verify_case
from .runner import load, save
from .semantic_design import MAX_ACTIONS, MAX_TURNS
from .strategy_lab import build

STUDY = "release-v13-source"
SEED = 1397813
PARENT_SHA = "3fab50cddc9dfbe9586e7b015f9d2ddaa2fa59e98eaf08ad920f4d74f38e449c"
LINKS_SHA = "1d58182520d2e62a60d21d04fb18ae260063fcb2d5afdf0f3c15af54283f36df"
ARMS = ("bare", "trace_A", "trace_B", "note_A", "note_B")
SLOTS = ("prefix", *ARMS, *ARMS)
EVALUATIONS = BLOCKS * len(LEVELS) * len(PHYSICAL)
CALL_CAP = len(SLOTS) * EVALUATIONS
LINK_KEYS = ("block", "learned", "cohort", "facts_sha256", "memory_sha256")


def source_links(bank, *, scripted=False):
    links = []
    for h in histories():
        row = bank[h["block"], h["learned"]]
        if (any(row[k] != h[k] for k in ("block", "learned", "cohort"))
                or not row["memory"] or len(row["facts"]) != 2
                or any(digest(canonical(row[f])) != row[f+"_sha256"] for f in ("memory", "facts"))):
            raise ValueError("Wrong history or unverified contents")
        links.append({k: row[k] for k in LINK_KEYS})
    if len(bank) != COHORTS or (not scripted and digest(canonical(links)) != LINKS_SHA):
        raise ValueError("Not the complete registered acquisition bank")
    return links


def archived_bank(report):
    if digest(canonical(report)+b"\n") != PARENT_SHA:
        raise ValueError("Unregistered parent report")
    bank = {(h["block"], h["learned"]): h for h in report["histories"]}
    source_links(bank)
    return bank


def cases():
    for row in histories():
        if row["learned"] != "A":
            continue
        b = row["block"]
        for current, level in product(PHYSICAL, LEVELS):
            yield dict(block=b, current=current, world=PHYSICAL[current], level=level, panel="fixed",
                       folder=f"b{b}-{current}-{level}", layout=f"release-{b}-4",
                       menu_seed=row["menu_seed"], anchor=row["anchor"], records_seed=SEED+4000000+10*b+4)


def schedule():
    jobs = [{k: c[k] for k in ("block", "current", "world", "level", "panel", "layout", "folder")}
            for c in cases()]
    Random(SEED+19).shuffle(jobs)
    rng = Random(SEED+31)
    for i, job in enumerate(jobs):
        order = list(ARMS)
        rng.shuffle(order)
        job.update(first_slot=1+len(SLOTS)*i, permutation=order, reader_model=SOURCE, probe="natural")
    return jobs


def make_plan(design):
    targets = sorted({c["target_sha256"] for c in design["evaluation"]})
    if len(targets) != 2 * BLOCKS or len(design["evaluation"]) != EVALUATIONS:
        raise ValueError("Missing release or unexpected target sharing")
    return dict(study=STUDY, seed=SEED, blocks=BLOCKS, cohorts=COHORTS, source_models=[SOURCE],
                parent_sha256=PARENT_SHA, source_links_sha256=LINKS_SHA, learning_tasks=0, memory_writes=0,
                evaluation_tasks=EVALUATIONS, total_decision_cap=CALL_CAP, max_actions=MAX_ACTIONS,
                max_turns=MAX_TURNS, google_max_output_tokens=OUTPUT_CAP, effort="high", schedule=schedule(),
                design_sha256=digest(canonical(design)+b"\n"), release_digests=targets)


def prepare(root):
    root.mkdir(parents=True, exist_ok=False)
    design = dict(study=STUDY, seed=SEED, evaluation=[])
    for c in cases():
        task = build(root/c["folder"], c["records_seed"], c["world"], c["panel"], c["level"],
                     menu_seed=c["menu_seed"])
        design["evaluation"].append(task.case | c | {"families": task.families})
    plan = make_plan(design)
    save(root/"design.json", design)
    save(root/"cross-plan.json", plan)
    return plan


def open_design(root):
    design, plan = load(root/"design.json"), load(root/"cross-plan.json")
    if (design["study"] != STUDY or design["seed"] != SEED or plan != make_plan(design)
            or CALL_CAP != 704 or MAX_TURNS != 3 or MAX_ACTIONS != 20):
        raise ValueError("Different design or schedule")
    inputs, targets = {}, {}
    for c, expected in zip(design["evaluation"], cases(), strict=True):
        if any(c[k] != v for k, v in expected.items()):
            raise ValueError("Unexpected case")
        if (inputs.setdefault((c["block"], c["level"]), c["families"]) != c["families"]
                or targets.setdefault((c["block"], c["current"]), c["target_sha256"]) != c["target_sha256"]):
            raise ValueError("Unmatched files or targets")
        verify_case(root, c)
    return design, plan


def slot(job, arm, turn):
    index = 0 if turn == 1 else 1 + (turn-2)*len(ARMS) + ARMS.index(arm)
    if not 1 <= turn <= MAX_TURNS or SLOTS[index] != arm:
        raise ValueError("Unexpected decision slot")
    return f'formal-{job["first_slot"]+index:04d}'


def allowed_slots(plan):
    if plan["study"] != STUDY or plan["total_decision_cap"] != CALL_CAP or plan["schedule"] != schedule():
        raise ValueError("Unexpected schedule")
    result = {}
    for job in plan["schedule"]:
        for i, arm in enumerate(SLOTS):
            turn = 1 if not i else 2 + (i-1)//len(ARMS)
            key = slot(job, arm, turn)
            result[key] = dict(model=SOURCE, block=job["block"], phase="evaluation", arm=arm, turn=turn)
    if len(result) != CALL_CAP:
        raise ValueError("Duplicate decision slot")
    return result
