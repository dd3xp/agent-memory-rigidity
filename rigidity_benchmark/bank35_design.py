"""A fixed history-exposure experiment conditional on all sixteen v34 authors."""
from itertools import permutations, product
from random import Random
from threading import Lock
import json

from research.build_reuse import canonical, digest
from .bank_exposure import MODES, templates
from .common34_design import BODY_BOUND, SOURCE, VIEWS, sources, plan as parent_plan

STUDY = "release-v35-record-bank"
PARENT = "a5f6049e8c71aa03cce53167feadbd137f553e88"
CAP, ATTEMPT_CAP = 192, 208
DRAWS = dict(heldout=355787456, template=2, order=676547330002368437,
             triplets=[3, 5, 3, 0, 4, 2, 3, 0, 1, 1, 0, 0, 0, 0, 4, 3,
                       4, 4, 2, 5, 3, 2, 1, 4, 2, 4, 4, 3, 2, 5, 4, 1,
                       3, 3, 3, 3, 4, 0, 5, 3, 0, 4, 3, 5, 1, 4, 1, 1,
                       5, 2, 2, 5, 5, 5, 3, 5, 2, 4, 5, 0, 0, 1, 1, 4])


def plan():
    parent = parent_plan()
    picked = templates(parent)[DRAWS["template"]]
    rng = Random(DRAWS["order"])
    choices = tuple(permutations(MODES))
    scene = slot = triplet = 0
    schedule = []
    for i, group in enumerate(parent["schedule"]):
        row = {k: group[k] for k in ("name", "owner", "edge", "contracts", "sources", "anchor_rank", "menu_seed")}
        # Use the two targets not shown with this panel in the parent study.
        # Complementing both bits preserves adjacency and balance over widths.
        row["edge"] = [target ^ 3 for target in row["edge"]]
        owner = dict(zip(row["contracts"], row["sources"], strict=True))
        windows = list(product(row["edge"], picked["widths"][i]))
        rng.shuffle(windows)
        sequence = []
        for window, (target, width) in enumerate(windows, 1):
            arms = list(VIEWS)
            rng.shuffle(arms)
            for arm in arms:
                order = sources(target)[arm]
                for index, mode in enumerate(choices[DRAWS["triplets"][triplet]]):
                    slot += 1
                    sequence.append(dict(slot=f"formal-{3600+slot:04}", goal="east", arm=arm,
                                         triplet=triplet, position=index, mode=mode, scene=scene,
                                         window=window, width=width, rotation=i % 3 if width > 1 else 0,
                                         target=target, reference=target ^ 2, source_order=order,
                                         note_owner=owner.get(order)))
                triplet += 1
            scene += 1
        schedule.append(dict(**row, heldout=DRAWS["heldout"]+i, sequence=sequence))
    if (scene, slot, triplet) != (16, CAP, 64):
        raise ValueError("Invalid design dimensions")
    return dict(study=STUDY, parent=PARENT, history_source=parent["study"],
                previous_design=digest(canonical(parent)), draws=json.loads(canonical(DRAWS)),
                seed=DRAWS["heldout"], model=SOURCE, cap=CAP, attempt_cap=ATTEMPT_CAP,
                max_body_bytes=BODY_BOUND, actions_left=19, decisions_left=1,
                workspaces=4, prefix="paid_catalog_only", schedule=schedule,
                roster_sha256=digest(canonical(schedule)))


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
    if set(allowed) != {f"formal-{n:04}" for n in range(3601, 3793)}:
        raise ValueError("Unregistered decision")
    return allowed


def bounded_sender(send):
    """Bound all physical sends, including byte-identical retries. One fresh worker."""
    lock = Lock()
    remaining = ATTEMPT_CAP

    def guarded(url, body, key, kind):
        nonlocal remaining
        if (kind != "google" or len(body) > BODY_BOUND
                or json.loads(body)["generationConfig"]["maxOutputTokens"] != 8192):
            raise ValueError("Unregistered provider or budget")
        with lock:
            if not remaining:
                raise RuntimeError("Physical attempt cap reached")
            remaining -= 1
        return send(url, body, key, kind)

    return guarded
