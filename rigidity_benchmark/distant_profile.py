"""Match the signed errors of all amount-correct triples while varying exchange paths."""
from collections import Counter
from itertools import product
from pathlib import Path
import json

from . import distant_jobs as jobs
from . import distant_revisions as revisions
from . import distant_alternatives as base


def translate(values):
    """Multiply by 1 - x^3 + x^6; the two chosen inputs cancel every negative term."""
    out = Counter(values)
    out.subtract(v+3 for v in values)
    out.update(v+6 for v in values)
    if set(out.values()) - {0, 1} or sum(out.values()) != len(values):
        raise ValueError("Not a set of five distinct offsets")
    return tuple(sorted(+out))


def tails():
    a = (0, 3, 54, 57, 60)
    b = (0, 3, 6, 45, 48)
    for left, right in ((a, translate(b)), (translate(a), b)):
        yield tuple(x-58 for x in left), tuple(x-27 for x in right)


def variants(group, layout, changed):
    for left, right in tails():
        task = jobs.heldout(group, layout, 4, changed, False)
        rows = {r["stream"]: r for r in task["streams"]}
        for name, offset in zip(group["names"][7:], left+right, strict=True):
            rows[name]["volume"] = 110 + group["volume_shift"] + (-offset if layout[0] else offset)
        if len({r["volume"] for r in rows.values()}) != 17:
            raise ValueError("Repeated row volumes")
        yield task


def profile(task, old, new):
    totals = {r["stream"]: r["volume"] for r in task["streams"]}
    return Counter((price, len(plan ^ old), len(plan ^ new),
                    sum(totals[s] for s in plan)-task["center"])
                   for plan, price in jobs.options(task, False).items())


def verify(group, layout):
    old_tasks, new_tasks = (list(variants(group, layout, fee)) for fee in (False, True))
    old, = base.minima(jobs.options(old_tasks[0]))
    new, = base.minima(jobs.options(new_tasks[0]))
    result = []
    for left, right in (old_tasks, new_tasks):
        a, b = jobs.options(left), jobs.options(right)
        same = (profile(left, old, new) == profile(right, old, new)
                and jobs.options(left, False) == jobs.options(right, False)
                and all(base.neighborhood(a, s) == base.neighborhood(b, s) for s in (old, new)))
        if not same or len(a) != 28 or len(b) != 28 or len(jobs.options(left, False)) != 145:
            raise ValueError("Unmatched error profile or different anchors")
    for stable, changed in zip(old_tasks, new_tasks, strict=True):
        summary = revisions.structure(stable, changed)
        result.append(dict(exchange=summary["two_row_exchange"], prices=summary["costs"],
                           three_step={r: v["from_old"][2] for r, v in summary["decreasing"].items()}))
    return result

def census(plan):
    from .distant49_design import allowed_slots
    allowed_slots(plan)
    reference, seen = None, 0
    for group, layout in product(plan["schedule"], jobs.LAYOUTS):
        pair = verify(group, layout)
        if reference is None:
            reference = pair
        if pair != reference:
            raise ValueError("Layout or instance drift")
        seen += 1
    return dict(offline=True, model_decisions=0, paired_settings=2*seen, amount_valid=145,
                delivered=28, signed_profile_distance=0, offsets=list(tails()), structures=reference)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v49-distant/plan.json"
    print(json.dumps(census(json.loads(path.read_bytes())), indent=2, sort_keys=True))
