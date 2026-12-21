"""Frozen same-author, opposite-goal checklist experiment."""
from itertools import combinations, product
from random import Random

from research.build_reuse import canonical, digest
from .pair36_design import ATTEMPT_CAP, BODY_BOUND, CAP, SOURCE, WIDTHS, bounded_sender, plan as previous
from .plan_scaffold import CHECKLIST, cell, examples, layouts

STUDY = "release-v37-checklist"
PARENT = "82c0222b8456b9e5923a1460084c5e6f9348be1f"
ARMS = ("F0", "F1", "O0", "O1")
DRAWS = dict(heldout=371526474, permutation=[0, 1, 3, 2], template=9,
             order=6218863297817604201, f_swap=3515614794, o_swap=3444207015)


def assignment(positions, f, o):
    if positions not in tuple(combinations(range(4), 2)) or f not in (0, 1) or o not in (0, 1):
        raise ValueError("Invalid role assignment")
    it = {True: iter(("F"+str(f), "F"+str(1-f))), False: iter(("O"+str(o), "O"+str(1-o)))}
    return [next(it[i in positions]) for i in range(4)]


def plan():
    before = previous()
    pattern = layouts()[DRAWS["template"]]
    rng = Random(DRAWS["order"])
    schedule, slot, named = [], 4000, set()
    for i, group in enumerate(before["schedule"]):
        fixed = {k: group[k] for k in ("name", "owner", "contracts", "sources", "anchor_rank", "menu_seed", "donor")}
        windows = list(product(WIDTHS, (False, True)))
        rng.shuffle(windows)
        sequence = []
        for window, (width, changed) in enumerate(windows, 1):
            scene = 8*i + window-1
            ref = cell(i, width, DRAWS["permutation"])
            writer = group["sources"][group["contracts"].index(ref)]
            named.add(writer)
            positions = rng.choice(tuple(combinations(range(4), 2)))
            arms = assignment(positions, (DRAWS["f_swap"] >> scene) & 1, (DRAWS["o_swap"] >> scene) & 1)
            for arm in arms:
                slot += 1
                note = arm.startswith("O")
                sequence.append(dict(slot=f"formal-{slot:04}", scene=scene, window=window, writer=writer,
                                     width=width, rotation=i % 3 if width > 1 else 0, arm=arm, changed=changed,
                                     target=ref ^ (3 if changed else 0), goal="both" if changed else "neither",
                                     reference=ref, source_order=ref if note else None,
                                     note_owner=writer if note else None, outlined=arm.endswith("1"),
                                     examples=list(examples(ref, width in pattern[i]))))
        schedule.append(dict(**fixed, heldout=DRAWS["heldout"] + i, sequence=sequence))
    if slot != 4000+CAP or named != set(range(1, 17)):
        raise ValueError("Uncovered original author or unexpected slots")
    return dict(study=STUDY, parent=PARENT, history_source=before["history_source"], checklist=list(CHECKLIST),
                previous_design=digest(canonical(before)), draws=dict(DRAWS), seed=DRAWS["heldout"],
                model=SOURCE, cap=CAP, attempt_cap=ATTEMPT_CAP, max_body_bytes=BODY_BOUND,
                actions_left=19, decisions_left=1, workspaces=4, prefix="paid_catalog_only",
                schedule=schedule, roster_sha256=digest(canonical(schedule)))


def check_plan(value):
    if canonical(value) != canonical(plan()):
        raise ValueError("File, history, order, or budget drift")
    return digest(canonical(value))


def allowed_slots(value):
    check_plan(value)
    allowed = {}
    for group in value["schedule"]:
        for item in group["sequence"]:
            tags = {k: v for k, v in item.items() if k != "slot"}
            allowed[item["slot"]] = dict(model=SOURCE, phase="evaluation", block=group["owner"],
                                         folder=group["name"], **tags)
    if set(allowed) != {f"formal-{n:04}" for n in range(4001, 4129)}:
        raise ValueError("Unregistered decision")
    return allowed


def verify_checkpoints(locked, rows, decisions, checkpoints):
    """The only outputs are one frozen assignment and its ordered transfer decisions."""
    roster = plan()
    names = list(allowed_slots(roster))
    hashes = locked["inputs"]
    if (locked["roster"] != roster["roster_sha256"] or set(hashes) != set(names)
            or [r["slot"] for r in rows] != names
            or any(len(s) != 64 or set(s)-set("0123456789abcdef") for s in hashes.values())):
        raise ValueError("Incomplete assignment")
    if set(checkpoints) != {"locked.json", *(s+".json" for s in names)} or checkpoints["locked.json"] != locked:
        raise ValueError("Unexpected or missing checkpoint")
    if len(decisions) != CAP or {c["slot"]: c["request_sha256"] for c in decisions} != hashes:
        raise ValueError("Unbound decisions")
    if any(checkpoints[r["slot"]+".json"] != r for r in rows):
        raise ValueError("Checkpoint differs from report")
    return len(rows)
