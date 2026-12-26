"""Precommitted replication of the priced ledger on fresh numerical instances."""
import json
from pathlib import Path

from research.build_reuse import canonical, digest
from .price44_design import anchor, ledger, optimize
from .price_replication import generate, validate
from .rollup43_design import (ATTEMPT_CAP, BODY_BOUND, CAP, LEDGERS, LEVELS, NAMES, SOURCE,
                              allowed_slots as schedule_tags, build as schedule, display)
from .rollup_geometry import PLANS


STUDY = "release-v45-price-replication"
PARENT = "37be6786a14512be929a6192077c5018623e3fdc"
CONTROL_SHA = "f60ccfb0adef0b224fab14d3c17a1d8e6621f33cc076b2f4edf3331d1ee41605"
CONTROL = Path(__file__).resolve().parents[1]/(
    "research/benchmark-results/identification-controls/price-replication/control.json")


def blocks():
    raw = CONTROL.read_bytes()
    if digest(raw) != CONTROL_SHA:
        raise ValueError("Independent replication bank changed")
    return json.loads(raw)["blocks"]


def build(draw):
    plan = schedule(draw)
    plan.update(study=STUDY, parent=PARENT, control_sha256=CONTROL_SHA)
    return plan


def allowed_slots(plan):
    if canonical(build(plan["draw"])) != canonical(plan):
        raise ValueError("Replication plan mismatch")
    return schedule_tags(schedule(plan["draw"]))


def qualification():
    regenerated = validate(generate())
    if canonical(regenerated) != canonical(json.loads(CONTROL.read_bytes())):
        raise ValueError("Offline construction changed")
    grid = {(x["block"], x["mirrored"], x["ledger"], x["width"], x["reversed_price"]): x
            for x in regenerated["checks"]}
    if len(grid) != 192 or len(PLANS) != 128:
        raise ValueError("Incomplete control grid")
    count = 0
    for block in blocks():
        for mirror in (False, True):
            g = dict(owner=block["number"], mirrored=mirror, names="EGABCDF", view="FCEAGBD")
            for j in range(2):
                if optimize(ledger(block, g, old=j)) != (22, anchor(g)):
                    raise ValueError("Prior task disagrees under aliasing")
                count += 1
            for kind in LEDGERS:
                for width in LEVELS:
                    for reverse in (False, True):
                        x = grid[block["number"], mirror, kind, width, reverse]
                        spec = ledger(block, g, item=dict(ledger=kind, width=width, changed=reverse))
                        best = x["optimal"]
                        if optimize(spec) != (x["costs"][best], display(best, g["names"])):
                            raise ValueError("Repriced optimum disagrees under aliasing")
                        count += 1
    return dict(model_calls=0, programs=count, plans_per_problem=len(PLANS),
                control_sha256=CONTROL_SHA, histories=6, evaluation_cells=len(grid),
                checks=count*len(PLANS))
