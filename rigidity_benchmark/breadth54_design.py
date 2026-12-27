"""Nested legal orders with fixed or increasing numbers of cost-saving alternatives."""

from collections import Counter

from research.build_reuse import canonical
from . import pick52_design as base
from .pick_cheaper_additions import compare, menu
from .three_pick_geometry import require


STUDY = "release-v54-better-choices"
PARENT = "f53b13340c018eec088ed41c3f0b9fd4fb604a20"
NEIGHBOR = 7
WIDTHS, CELLS, WRITERS = base.WIDTHS, base.CELLS, base.WRITERS
CAP, ATTEMPT_CAP, BODY_BOUND = base.CAP, base.ATTEMPT_CAP, base.BODY_BOUND
assign, lottery, SOURCE = base.assign, base.lottery, base.SOURCE


def build(seed):
    plan = base.build(seed)
    plan.update(study=STUDY, parent=PARENT, neighbor_price=NEIGHBOR, tariff_axis="split")
    for family in plan["schedule"]:
        for scene in family["sequence"]:
            scene["split"] = scene.pop("many")
    return plan


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Exposure plan changed")
    standard = base.allowed_slots(base.build(plan["seed"]))
    for entry in standard.values():
        if entry["phase"] == "evaluation":
            entry["split"] = entry.pop("many")
    return standard


def job(family, scene):
    rows = menu(family, scene["changed"], scene["split"], NEIGHBOR)
    return base.display(family, rows, family["limits"][WIDTHS.index(scene["width"])])


def qualification(plan):
    allowed_slots(plan)
    shapes, tasks = set(), set()
    for g in plan["schedule"]:
        shapes.add(canonical(g["blocks"]))
        tasks.update(map(canonical, g["old"]))
        for c in (False, True):
            conditions = compare(g, c, NEIGHBOR)
            for key, expected in (("flat", [0, 1, 1, 1, 1]), ("split", [0, 1, 26, 51, 76])):
                require([v[key]["more_expensive"] for v in conditions] == (expected if c else [0]*5))
            require([v["best"] for v in conditions] == ([18, 14, 14, 14, 14] if c else [12]*5))
        require(Counter((s["width"], s["changed"], s["split"]) for s in g["sequence"])
                == Counter({cell: 2 for cell in CELLS}))
        for a, b in zip(g["sequence"][::2], g["sequence"][1::2], strict=True):
            require(a["scene"] == b["scene"] and job(g, a) == job(g, b))
            tasks.add(canonical(job(g, a)))
    require(len(shapes) == WRITERS and len(tasks) == WRITERS*(2+len(CELLS)))
    return dict(model_calls=0, histories=WRITERS, practice=2*WRITERS, numeric_jobs=len(tasks),
                heldout_pairs=WRITERS*len(CELLS), widths=list(WIDTHS), neighbor_price=NEIGHBOR,
                repriced_old=18, stable_old=12, repriced_open_optimum=14, best_count=1,
                repriced_cheaper_flat=[0, 1, 1, 1, 1], repriced_cheaper_split=[0, 1, 26, 51, 76],
                old_component=[1, 8, 8, 8, 8], extra_price_flat=[19], extra_prices_split=[16, 22])
