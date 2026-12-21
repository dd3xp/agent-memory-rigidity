"""One evaluation per note condition on a fixed pair of complementary examples."""
from collections import Counter
from itertools import combinations, product
from random import Random
from threading import Lock
import json

from research.build_reuse import canonical, digest
from .bank35_design import plan as previous
from .common34_design import BODY_BOUND, SOURCE, VIEWS, order, sources

STUDY = "release-v36-paired-examples"
PARENT = "21307aa6d7894ee9d19f17736596a67e7cb41879"
CAP, ATTEMPT_CAP = 128, 144
DRAWS = dict(heldout=368449390, template=57, order=557641363399191984, swap=3761450722)
WIDTHS = (1, 2, 3, 4)


def templates():
    """Each panel puts the east-stale example first twice per target and half per width."""
    return [v for v in product(combinations(WIDTHS, 2), repeat=4)
            if all(sum(w in subset for subset in v) == 2 for w in WIDTHS)]


def plan():
    before = previous()
    options = templates()
    if len(options) != 90:
        raise ValueError("Changed position randomization")
    first = options[DRAWS["template"]]
    rng = Random(DRAWS["order"])
    schedule, slot, balance = [], 3800, Counter()
    for i, group in enumerate(before["schedule"]):
        row = {k: group[k] for k in ("name", "owner", "edge", "contracts", "sources", "anchor_rank", "menu_seed")}
        owner = dict(zip(row["contracts"], row["sources"], strict=True))
        windows = list(product(row["edge"], WIDTHS))
        rng.shuffle(windows)
        sequence = []
        for window, (target, width) in enumerate(windows, 1):
            scene = i*8 + window - 1
            leader = "east" if width in first[i] else "west"
            balance[width, leader] += 1
            for arm in order(scene, rng, DRAWS["swap"]):
                slot += 1
                source = sources(target)[arm]
                sequence.append(dict(slot=f"formal-{slot:04}", goal="east", arm=arm, first_example=leader,
                                     scene=scene, window=window, width=width, rotation=i % 3 if width > 1 else 0,
                                     target=target, reference=target ^ 2, source_order=source,
                                     note_owner=owner.get(source)))
        schedule.append(dict(**row, heldout=DRAWS["heldout"]+i, sequence=sequence, donor=(i+1) % 4 + 1))
    if len(balance) != 8 or set(balance.values()) != {4} or slot != 3800+CAP:
        raise ValueError("Incomplete matched scenes")
    return dict(study=STUDY, parent=PARENT, history_source=before["history_source"],
                previous_design=digest(canonical(before)), draws=dict(DRAWS),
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
    if set(allowed) != {f"formal-{n:04}" for n in range(3801, 3929)}:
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
