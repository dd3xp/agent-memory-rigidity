"""Pair product identities, keeping real non-publications in the planned denominator."""
from collections import Counter

from research.build_reuse import canonical
from .compvis32_score import cohort, score_item
from .facts33_design import CAP, STUDY, check_plan
from .factual_note_margins import margins
from .receipt_conflict_control import OUTCOMES


def summarize(plan, report):
    check_plan(plan)
    enrollment = report["enrollment"]
    if (report["study"] != STUDY or enrollment["blocks"] != [1, 2, 3, 4]
            or cohort(plan, enrollment["rows"]) != enrollment["blocks"] or len(report["rows"]) != CAP):
        raise ValueError("Incomplete inherited enrollment or transfer")
    records = iter(report["rows"])
    pairs = []
    for group in plan["schedule"]:
        trials = {}
        for item in group["sequence"]:
            row = next(records)
            if (row["group"] != group["name"] or canonical({k: row[k] for k in item}) != canonical(item)):
                raise ValueError("Reordered, missing or foreign decision")
            policy = "plus" if item["augmented"] else "facts"
            trials[policy] = score_item(group, row)
            if item["offset"] == 1:
                if set(trials) != {"plus", "facts"}:
                    raise ValueError("Incomplete policy pair")
                tags = {k: v for k, v in item.items() if k not in ("slot", "offset", "augmented")}
                pairs.append(dict(**tags, panel=group["owner"], plus_first=not item["augmented"], **trials))
                trials = {}
    if sorted(p["pair"] for p in pairs) != list(range(64)):
        raise ValueError("Missing or repeated pair")
    def routes(arm):
        return [(p["facts"]["route"], p["plus"]["route"]) for p in pairs if p["arm"] == arm]
    stable = Counter(routes("current"))
    return dict(pairs=pairs, registered=margins(routes("stale")),
                stable={a: {b: stable[a, b] for b in OUTCOMES} for a in OUTCOMES})
