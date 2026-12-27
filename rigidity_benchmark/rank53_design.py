"""Paired rank displays with identical attainable costs across five widths."""

from collections import Counter

from research.build_reuse import canonical
from . import pick52_design as base
from .pick52_price_ranks import CUES, compare, quote_rows
from .three_pick_geometry import require


STUDY = "release-v53-item-ranks"
PARENT = "c75f895995099c368756fe7c04529df96f088ee0"
WIDTHS, CELLS, WRITERS = base.WIDTHS, base.CELLS, base.WRITERS
CAP, ATTEMPT_CAP, BODY_BOUND = base.CAP, base.ATTEMPT_CAP, base.BODY_BOUND
assign, lottery, SOURCE = base.assign, base.lottery, base.SOURCE


def build(seed):
    # Reuse only the numeric generator. A new seed fixes the histories and task order.
    plan = base.build(seed)
    plan.update(study=STUDY, parent=PARENT, tariff="few", display_axis="interior")
    for family in plan["schedule"]:
        for x in family["sequence"]:
            x["interior"] = x.pop("many")
    return plan


def allowed_slots(plan):
    if canonical(plan) != canonical(build(plan["seed"])):
        raise ValueError("Changed menu, schedule or display condition")
    slots = {}
    for family in plan["schedule"]:
        meta = dict(model=SOURCE, block=family["owner"])
        for slot, stage in zip(family["acquisition"], ("old1", "old2", "write"), strict=True):
            slots[slot] = dict(**meta, phase="acquisition", stage=stage)
        for x in family["sequence"]:
            slots[x["slot"]] = dict(**meta, phase="evaluation", **x)
    require(sorted(slots) == [f"formal-{i:04}" for i in range(1, CAP+1)])
    return slots


def job(family, scene):
    if type(scene["interior"]) is not bool:
        raise ValueError("Bad display indicator")
    rows = quote_rows(family, scene["changed"], False, CUES[scene["interior"]])
    return base.display(family, rows, family["limits"][WIDTHS.index(scene["width"])])


def qualification(plan):
    allowed_slots(plan)
    tasks, shapes = set(), set()
    for family in plan["schedule"]:
        shapes.add(canonical(family["blocks"]))
        tasks.update(map(canonical, family["old"]))
        for changed in (False, True):
            base.check_prices(family, changed)
            result = compare(family, changed, False)
            require(all(p["optimal"] == 1 for p in result["panels"]))
            require(result["altered_rejection_bills"] == 1406)
        counts = Counter((s["width"], s["changed"], s["interior"]) for s in family["sequence"])
        require(counts == Counter({cell: 2 for cell in CELLS}))
        for x, y in zip(family["sequence"][::2], family["sequence"][1::2], strict=True):
            require(x["scene"] == y["scene"] and job(family, x) == job(family, y))
            tasks.add(canonical(job(family, x)))
    require(len(shapes) == WRITERS and len(tasks) == WRITERS*(2+len(CELLS)))
    return dict(model_calls=0, histories=WRITERS, practice=2*WRITERS, numeric_jobs=len(tasks),
                heldout_pairs=WRITERS*len(CELLS), widths=list(WIDTHS), unchanged_success_costs=True,
                rejected_bills_changed_per_scene=1406, optimal_per_case=1,
                old_component=[1, 8, 8, 8, 8], dearer_items_repriced=[[0, 0, 0], [4, 5, 1]],
                repriced_row_minima=dict(matched_candidates=20, feasible=0))
