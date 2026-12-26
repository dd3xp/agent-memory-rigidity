"""Frozen, paired tolerance experiment with six distinct acquisition histories."""
from copy import deepcopy
from pathlib import Path
from random import Random
import json

from research.build_reuse import canonical, digest
from .rollup_geometry import invert
from .rollup_tolerance import BASE, EDIT

STUDY = "release-v43-nested-rollup"
SOURCE = "gemini-3.5-flash-lite"
PARENT = "b16b5b03f3f192b5e484c09a0d82cef04ef2e135"
CAP, ATTEMPT_CAP, BODY_BOUND = 210, 220, 32768
CONTROL_SHA = "82313fd84365873306b0aad38b6c3ac3ba0a550105cfb6a28a314d0a2a988ef0"
CONTROL = Path(__file__).resolve().parents[1] / (
    "research/benchmark-results/identification-controls/rollup-tolerance/control.json")
NAMES = "ABCDEFG"
LEVELS = range(1, 5)
LEDGERS = ("growing", "flat")


def blocks():
    raw = CONTROL.read_bytes()
    if digest(raw) != CONTROL_SHA:
        raise ValueError("Unpinned ledger construction")
    return json.loads(raw)["blocks"]


def display(bits, names):
    """Each internal position has a persistent stream name. Public bits use ABCDEFG order."""
    return "".join(bits[names.index(n)] for n in NAMES)


def internal(bits, names):
    return "".join(bits[NAMES.index(n)] for n in names)


def build(draw):
    """A separate independent coin per pair. No choices depend on provider outcomes."""
    if (set(draw) != {"seed", "coins"} or len(draw["seed"]) != 64 or len(draw["coins"]) != 96
            or not set(draw["coins"]) <= set("01")):
        raise ValueError("Expected a 256-bit shuffle seed and 96 pair coins")
    rng = Random(int(draw["seed"], 16))
    mirror = sorted(rng.sample(range(1, 7), 3))
    order = rng.sample(range(1, 7), 6)
    groups, assignments = [], iter(draw["coins"])
    slot = 19
    for group in order:
        names = "".join(rng.sample(NAMES, 7))
        view = "".join(rng.sample(NAMES, 7))
        acquisition = [f"formal-{n:04}" for n in range(3*group-2, 3*group+1)]
        cells = [(method, changed, tick) for method in LEDGERS for changed in (False, True)
                 for tick in LEVELS]
        rng.shuffle(cells)
        sequence = []
        for index, (method, changed, tick) in enumerate(cells):
            scene = 16*(group-1)+index+1
            coin = int(next(assignments))
            for pos in (0, 1):
                sequence.append(dict(slot=f"formal-{slot:04}", scene=scene, ledger=method,
                                     changed=changed, width=tick, position=pos+1,
                                     arm="note" if coin == pos else "off"))
                slot += 1
        groups.append(dict(owner=group, mirrored=group in mirror, names=names, view=view,
                           acquisition=acquisition, sequence=sequence))
    return dict(study=STUDY, parent=PARENT, model=SOURCE, control_sha256=CONTROL_SHA,
                max_body_bytes=BODY_BOUND, attempt_cap=ATTEMPT_CAP,
                draw=deepcopy(draw), schedule=groups)


def check_plan(plan):
    if canonical(plan) != canonical(build(plan["draw"])):
        raise ValueError("Altered schedule")
    for group in plan["schedule"]:
        if (sorted(group["names"]) != list(NAMES) or sorted(group["view"]) != list(NAMES)
                or len({(x["ledger"], x["changed"], x["width"], x["arm"])
                        for x in group["sequence"]}) != 32):
            raise ValueError("Missing or repeated condition")


def allowed_slots(plan):
    check_plan(plan)
    allowed = {}
    for g in plan["schedule"]:
        for stage, slot in zip(("old1", "old2", "write"), g["acquisition"], strict=True):
            allowed[slot] = dict(model=SOURCE, phase="acquisition", block=g["owner"], stage=stage)
        for x in g["sequence"]:
            tags = {k: v for k, v in x.items() if k != "slot"}
            allowed[x["slot"]] = dict(model=SOURCE, phase="evaluation", block=g["owner"], **tags)
    if set(allowed) != {f"formal-{n:04}" for n in range(1, CAP+1)}:
        raise ValueError("Slot mismatch")
    return allowed


def ledger(block, group, *, item=None, old=None):
    if group["owner"] != block["number"] or (old is None) == (item is None):
        raise ValueError("Expected one matched ledger")
    if old is not None:
        a = block["old"][old]
        volumes, change, tolerance = a["volumes"], False, 4
    else:
        a = block["ledgers"]
        volumes, change, tolerance = a[item["ledger"]], item["changed"], item["width"]
    target = (33 if group["mirrored"] else 20) + ((-2 if group["mirrored"] else 2) if change else 0)
    records = dict(zip(group["names"], zip(a["amounts"], volumes, strict=True), strict=True))
    return dict(streams=[dict(stream=n, amount=records[n][0], volume=records[n][1])
                         for n in group["view"]], target=target, tolerance=tolerance, center=14)


def anchor(group, repair=False):
    bits = EDIT if repair else BASE
    return display(invert(bits) if group["mirrored"] else bits, group["names"])


def qualification():
    """Check the fixed pool against the event engine, native graph and independent sums."""
    from .rollup_tolerance import control
    result = control()
    if canonical(result["blocks"]) != canonical(blocks()):
        raise ValueError("Published control and generation differ")
    return dict(programs=result["heldout_checks"], executed=result["plan_evaluations"],
                all_sets=6, conditions=192, control_sha256=CONTROL_SHA, model_calls=0)
