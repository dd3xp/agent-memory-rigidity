"""Use the same v61 interface on the original and price-matched menus."""

from . import assigned_advance as graph
from . import timing61_request as base
from .inspection_timing import CHECK, STAGE, WAIVE
from .schedule_offers import require


def opening(r):
    require(r["start"] == "assigned")
    return ((STAGE[r["paid"]],)*2,)


def prefixes(r):
    yield opening(r)
    for action in (CHECK, WAIVE):
        yield opening(r) + ((action, action),)


def material(g, r, prefix):
    require(prefix in tuple(prefixes(r)))
    data = base.material(g, r, prefix)
    data["rates"] = {tag: dict(zip(g["names"], card, strict=True))
                     for tag, card in zip(base.tags(g), graph.menu(r["menu"]), strict=True)}
    return data


def request(g, r, prefix, history, note):
    slot = r["visits"][len(prefix)-1]
    return base.decide(slot, material(g, r, prefix), history, note)


def matched_jobs(g):
    """In a B/C pair only the recorded booking changes, even after the check decision."""
    jobs = {r["cell"]: r for r in g["sequence"]}
    for loss in ("4", "10"):
        left, right = (jobs[k+loss] for k in "BC")
        for a, b in zip(prefixes(left), prefixes(right), strict=True):
            x, y = material(g, left, a), material(g, right, b)
            require(x["recorded"].pop(0) != y["recorded"].pop(0) and x == y)
    job = jobs["A4"]
    for prefix in prefixes(job):
        require(material(g, job, prefix) == base.material(g, job, prefix))
