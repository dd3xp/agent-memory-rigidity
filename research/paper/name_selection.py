"""Selection induced by requiring a common relabeling, with a synthetic control.

Only public task geometry enters the counts. The synthetic pair is never
assigned to a writer, and no recorded response is scored on a modified task.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
import json
from random import Random

from research.paper.name_geometry import (
    A, B, EXCHANGE, endpoints, fee, legal, lost, symmetries,
)
from rigidity_benchmark import openness47_design as jobs
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.schedule_offers import require


def distance(x, y):
    return len(set(x) - set(y))


@lru_cache(maxsize=None)
def shortest(f, descending, step=1):
    """Number of legal edits. An edit can replace at most step selected items."""
    seen, frontier = {A}, {A}
    for length in range(1, len(f)):
        frontier = {y for x in frontier for y in f - seen
                    if distance(x, y) <= step and (not descending or fee(y) < fee(x))}
        if B in frontier:
            return length
        if not frontier:
            break
        seen.update(frontier)
    return None


def bridges(f):
    """An exchange between the last two roles must keep both other roles."""
    u, v = ({t[:2] for t in f if t[2] == k} for k in (5, 6))
    return len(u & v)


def crossing_check(rows):
    """Report where a sufficient obstruction is also exact on finite support."""
    counts = Counter()
    for v, f in rows:
        gap = abs(v[5] - v[6])
        crossings = bridges(f)
        require(f == family(v))
        require((gap > 2) == (crossings == 0) == (shortest(f, False) is None))
        counts[str(crossings)] += 1
    return dict(counts)


def selection(pairs):
    selected, excluded = Counter(), Counter()
    for f, g in pairs:
        common = symmetries(f) & symmetries(g) & endpoints()
        length = shortest(f, True)
        require(length == shortest(f, False))
        require(shortest(g, True) == shortest(g, False) == 3)
        counts = selected if common else excluded
        counts[str(length) if length else "disconnected"] += 1
    return dict(total=len(pairs), selected=dict(selected), excluded=dict(excluded))


def family(v):
    """Volumes before the generator's common offset of ten per row."""
    return frozenset((i, j, k) for i, j, k in jobs.TRIPLES
                     if 13 <= v[i] + v[j] + v[k] <= 15)


def profile(f):
    return sorted((distance(t, A), distance(t, B), fee(t)) for t in f)


def variants():
    """Move A and B to opposite allowed boundaries, keeping their sum fixed."""
    by_family = defaultdict(list)
    values = range(1, 13)
    for a, b, c, d in product(values, repeat=4):
        left, right = 15-a-b, 13-c-d
        if left not in values or right not in values:
            continue
        for m in range(3, 9):
            v = (a, b, c, d, m, left, right)
            f = family(v)
            if len(f) == 8 and not lost(f, EXCHANGE):
                by_family[f, m].append(v)
    return by_family


def matching():
    """Hold both outer widths fixed, count each pair of volume vectors once."""
    patterns, _ = jobs.bank()
    candidates = variants()
    supersets = {(f, m): {frozenset(g) for g in patterns[m, 16]
                           if f < set(g) and not lost(frozenset(g), EXCHANGE)}
                 for f, m in candidates}
    for (f, m), blocked in candidates.items():
        if shortest(f, False) is not None:
            continue
        for (g, n), linked in candidates.items():
            if n != m or not shortest(g, True) or profile(f) != profile(g):
                continue
            common = supersets[f, m] & supersets[g, m]
            if not common or not patterns[m, 2]:
                continue
            wide = min(v for h in common for v in patterns[m, 16][tuple(sorted(h))])
            for x, y in product(blocked, linked):
                yield x, y, wide


def greedy(f):
    """Trace only unique cheapest improvements on the constructed jobs."""
    path = [A]
    while True:
        t = path[-1]
        options = [q for q in f if distance(t, q) == 1 and fee(q) < fee(t)]
        if not options:
            return path
        target = min(map(fee, options))
        best, = [q for q in options if fee(q) == target]
        path.append(best)


def rank(pair):
    """Most shared answers, then smallest total volume edit, then lexical order."""
    x, y, _ = pair
    return -len(family(x) & family(y)), sum(abs(a-b) for a, b in zip(x, y)), pair


def single(m):
    """One synthetic singleton with the same total volume and centre as practice."""
    for a, b, c, d, e in product(range(1, 13), repeat=5):
        v = (a, b, c, d, e, 14-a-b, 14+m-c-d-e)
        if min(v) >= 1 and max(v) <= 12 and family(v) == {A}:
            return v
    raise ValueError("No matching single")


def check_sheet(eight, wide):
    """Build a synthetic four-width sheet and pass it through the original checks."""
    patterns, _ = jobs.bank()
    m = eight[4]
    two = min(v for choices in patterns[m, 2].values() for v in choices)
    rows = single(m), two, eight, wide
    group = dict(names="".join(jobs.NAMES), view="".join(reversed(jobs.NAMES)),
                 old=jobs.old_jobs(Random(1)), amounts=[17]*5+[23]*2,
                 jitter=[[s, -s, 0, 0, 0, 0, 0] for s in (-1, 1)],
                 volumes=[[x+10 for x in v] for v in rows])
    jobs.qualify_geometry(group)
    for w, v in zip(jobs.WIDTHS, rows, strict=True):
        require(legal(group, w) == family(v))
        if w > 1:
            require(not lost(family(v), EXCHANGE))
    return group


def witness(pair):
    x, y, wide = pair
    f, g = family(x), family(y)
    u, v = check_sheet(x, wide), check_sheet(y, wide)
    require(all(u[key] == v[key] for key in u if key != "volumes"))
    require(all(u["volumes"][i] == v["volumes"][i] for i in (0, 1, 3)))
    require(profile(f) == profile(g))
    left, right = greedy(f), greedy(g)
    require(left == right[:3] and left[-1] != B and right[-1] == B)
    require(len(f & g) == 6 and shortest(f, False) is None and shortest(g, True) == 4)
    require(shortest(f, True, 2) == 2)
    return dict(synthetic_only=True, shared_answers=len(f & g),
                endpoint_profile=[list(row) for row in profile(f)],
                blocked_bridges=bridges(f), linked_bridges=bridges(g),
                blocked_volumes=u["volumes"][2], linked_volumes=v["volumes"][2],
                shared_total=sum(u["volumes"][2]), blocked_greedy=list(map(fee, left)),
                linked_greedy=list(map(fee, right)), blocked_two_exchange_steps=2)


def calculate():
    schedule = replica()["schedule"]
    sheets = [(legal(g, 8), legal(g, 16)) for g in schedule]
    patterns, eligible = jobs.bank()
    bank = {(frozenset(x), frozenset(y)) for _, x, y in eligible}
    frozen_crossings = crossing_check(
        (tuple(v-10 for v in row["volumes"][2]), f)
        for row, (f, _) in zip(schedule, sheets, strict=True))
    bank_crossings = crossing_check(
        (v, frozenset(f)) for (_, w), group in patterns.items() if w == 8
        for f, vectors in group.items() for v in vectors)
    pairs = list(matching())
    types = {(family(x), family(y)) for x, y, _ in pairs}
    shared = Counter(str(len(f & g)) for f, g in types)
    by_vector = Counter(str(len(family(x) & family(y))) for x, y, _ in pairs)
    require(all(shortest(f, False) is None and shortest(g, True) == 4 for f, g in types))
    return dict(kind="offline_selection_and_constructed_pairs_no_observations",
                frozen=selection(sheets), generator=selection(bank),
                crossings=dict(frozen=frozen_crossings, bank_eight_volumes=bank_crossings),
                synthetic=dict(family_pairs=len(types), family_pairs_by_overlap=dict(shared),
                               volume_pairs=len(pairs), volume_pairs_by_overlap=dict(by_vector),
                               example=witness(min(pairs, key=rank))))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
