"""Describe single-factor switches on matched delivered v65 decisions."""

from collections import Counter

from .rollup_cue_score import COMPARISONS, _observations
from .rollup_cues import CELLS, terms
from .schedule_offers import require


AXES = ("price", "name", "position")
STATES = ("aligned", "opposite", "fixed_a", "fixed_b")


def _links(axis):
    for c in CELLS:
        if not c[axis]:
            yield c, c[:axis]+(True,)+c[axis+1:]


def _category(left, right):
    if left == right:
        return "fixed_a" if left == 1 else "fixed_b"
    return "aligned" if left == 1 else "opposite"


def _state(panel, left, right):
    x, y = panel[left], panel[right]
    if x is None or y is None:
        return "unknown"
    if not x[0] or not y[0]:
        return "miss"
    return _category(x[0], y[0])


def _summary(counts, assigned):
    a, b = {}, {}
    for side, part in enumerate((a, b)):
        for state in STATES:
            part[state] = sum(n for k, n in counts.items() if isinstance(k, tuple) and k[side] == state)
        part.update(flips=part["aligned"]+part["opposite"], net=part["aligned"]-part["opposite"])
    joint = assigned-counts["unknown"]-counts["miss"]
    require(joint == sum(a[s] for s in STATES) == sum(b[s] for s in STATES))
    return dict(assigned=assigned, unknown=counts["unknown"], miss=counts["miss"],
                joint=joint, focus=a, reference=b, net_difference=a["net"]-b["net"],
                only_focus=a["flips"]-counts["both"], only_reference=b["flips"]-counts["both"],
                both_flip=counts["both"], opposite_flips=counts["opposed"])


def _count(links):
    counts = Counter()
    for a, b in links:
        if "unknown" in (a, b):
            counts["unknown"] += 1
        elif "miss" in (a, b):
            counts["miss"] += 1
        else:
            counts[a, b] += 1
            if a in STATES[:2] and b in STATES[:2]:
                counts["both"] += 1
                counts["opposed"] += int(a != b)
    return _summary(counts, len(links))


def _match(pairs):
    complete = [(a, b) for a, b in pairs if all(v and v[0] for p in (a, b) for v in p.values())]
    reference = [terms({c: a[c][0]-b[c][0] for c in CELLS}) for a, b in complete]
    result = {}
    for axis, key in enumerate(AXES):
        links = tuple(_links(axis))
        require(len(links) == 4 and {c for link in links for c in link} == set(CELLS))

        def collect(group):
            return _count([(_state(a, x, y), _state(b, x, y)) for a, b in group for x, y in links])

        full = collect(complete)
        require(full["joint"] == len(complete)*4)
        require(2*full["net_difference"] == sum(t[key] for t in reference))
        result[key] = dict(observed=collect(pairs), complete=full)
    return dict(assigned=len(pairs), complete=len(complete), axes=result)


def edges(groups, panels):
    """Only counts leave this function. Edges within a history are not replicates."""
    owners = [g["owner"] for g in groups]
    require(len(owners) == 32 and set(owners) == set(panels) == set(range(1, 33)))
    readings = [_observations(g, panels[g["owner"]]) for g in groups]
    return {a+"_vs_"+b: _match([(r[a], r[b]) for r in readings]) for a, b in COMPARISONS}
