"""Fixed-roster task families for the distant-alternative experiment, no model access."""
from collections import Counter
from copy import deepcopy
from itertools import product
from random import Random

from . import distant_alternatives as geometry
from .rollup43_request import ORDERS


NAMES = "ABCDEFGHIJKLMNOPQ"
WIDTHS = (4, 20, 36, 52)
LAYOUTS = tuple(product((False, True), repeat=2))


def _rename(job, names, order):
    output = deepcopy(job)
    for row in output["streams"]:
        row["stream"] = names[NAMES.index(row["stream"])]
        row["prices"] = dict(zip(ORDERS, row["prices"], strict=True))
    output["streams"].sort(key=lambda r: order.index(r["stream"]))
    return output


def options(job, check_volume=True):
    raw = deepcopy(job)
    for row in raw["streams"]:
        row["prices"] = tuple(row["prices"][k] for k in ORDERS)
    return dict(geometry.plans(raw, check_volume=check_volume))


def _matching_values(rng, domain, total):
    """Draw two anchor values, derive the third and fill the other rows without ties."""
    possible = list(domain)
    for _ in range(200):
        a, b = rng.sample(possible, 2)
        f = total-a-b
        if f in domain and f not in (a, b):
            rest = iter(rng.sample([v for v in possible if v not in (a, b, f)], len(NAMES)-3))
            marked = dict(A=a, B=b, F=f)
            return [marked[n] if n in marked else next(rest) for n in NAMES]
    raise ValueError("Anchor cannot be drawn within the design cap")


def _practice(rng, target, center):
    """Require several amount matches, one acceptable plan, and no tariff ambiguity."""
    for _ in range(500):
        job = geometry.build(0, False, False, False, False)
        amounts = _matching_values(rng, range(48, 84), target)
        volumes = _matching_values(rng, range(21, 220), center+rng.randint(-17, 17))
        job.update(target=target, center=center)
        for row, a, v in zip(job["streams"], amounts, volumes, strict=True):
            row.update(amount=a, volume=v)
        prices = dict(geometry.plans(job, check_volume=False))
        if 3 <= len(prices) <= 18 and geometry.minima(prices) == {geometry.OLD}:
            if dict(geometry.plans(job)) == {geometry.OLD: 62}:
                return job
    raise ValueError("No admissible practice item within numeric draw cap")


def family(seed):
    """Generate two old tasks without accessing the held-out layout, width or prices."""
    rng = Random("rollup-family-" + seed)
    names = "".join(rng.sample(NAMES, len(NAMES)))
    order = "".join(rng.sample(NAMES, len(NAMES)))
    amount = rng.randrange(36, 45)
    volume = rng.randrange(-8, 15)
    old = [_rename(_practice(rng, 59+3*amount, 330+3*volume), names, order) for _ in range(2)]
    if old[0] == old[1]:
        raise ValueError("The two practice jobs must differ")
    return dict(names=names, order=order, old=old, amount_shift=amount, volume_shift=volume)


def heldout(group, layout, width, changed, spread):
    if (tuple(layout) not in LAYOUTS or any(type(a) is not bool for a in (*layout, changed, spread))
            or type(width) is not int or width not in WIDTHS):
        raise ValueError("Unknown held-out setting")
    job = geometry.build(WIDTHS.index(width), changed, *layout, spread)
    for row in job["streams"]:
        row["amount"] += group["amount_shift"]
        row["volume"] += group["volume_shift"]
    job["target"] += 3*group["amount_shift"]
    job["center"] += 3*group["volume_shift"]
    return _rename(job, group["names"], group["order"])


def qualify(group):
    """Validate all counterfactual layouts, including those never served."""
    names, order = group["names"], group["order"]
    if sorted(names) != list(NAMES) or sorted(order) != list(NAMES):
        raise ValueError("Bad names or presentation")
    anchor = frozenset(names[NAMES.index(k)] for k in geometry.OLD)
    if len(group["old"]) != 2 or group["old"][0] == group["old"][1]:
        raise ValueError("Bad practice history")
    reference = heldout(group, LAYOUTS[0], 4, False, False)
    for job in group["old"]:
        if (any(job[k] != reference[k] for k in ("target", "center", "tolerance"))
                or any(x[k] != y[k] for x, y in zip(job["streams"], reference["streams"], strict=True)
                       for k in ("stream", "prices"))):
            raise ValueError("Historical budget, roster or tariff drift")
        relaxed = options(job, False)
        if (options(job) != {anchor: 62} or geometry.minima(relaxed) != {anchor}
                or not 3 <= len(relaxed) <= 18):
            raise ValueError("Unexpected old task")
    checked = 0
    winners = Counter()
    for layout, changed in product(LAYOUTS, (False, True)):
        prior = None
        for width in WIDTHS:
            tight, spread = [heldout(group, layout, width, changed, s) for s in (False, True)]
            a, b = options(tight), options(spread)
            price = 74 if changed else 62
            best, = geometry.minima(a)
            if (a[anchor] != price or b[anchor] != price or len(a) != width or a.keys() != b.keys()
                    or geometry.minima(b) != {best} or min(a.values()) != 62 or min(b.values()) != 62
                    or prior is not None and not prior.items() < a.items()):
                raise ValueError("Unmatched anchors or widths")
            if changed:
                winners[width, best] += 1
            prior = a
            checked += 2
    if len(winners) != 8 or set(winners.values()) != {2}:
        raise ValueError("One winner disclosed by history")
    return dict(practice_jobs=2, counterfactuals=checked, candidate_winners=2)
