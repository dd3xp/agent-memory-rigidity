"""What can changing stream names diagnose on public rollup jobs?

Coordinates are numerical roles. p[i] is the row that receives role i's
old name. A fixed string of actions by name thus sends triple T to p(T).
No responses, histories, or model queries enter this calculation.
"""
from collections import Counter
from functools import lru_cache
from itertools import combinations, permutations
import json
from math import factorial

from rigidity_benchmark import openness47_design as jobs
from rigidity_benchmark.awm64_design import replica
from rigidity_benchmark.rollup_relabel import EXCHANGE, presentation
from rigidity_benchmark.schedule_offers import require


def marked(code):
    return tuple(i for i, x in enumerate(code) if x == "1")


ROLES = tuple(range(7))
TRIPLES = tuple(combinations(ROLES, 3))
A, B = marked(jobs.A), marked(jobs.B)


def fee(t):
    """Changed tariff. The original bill on the same roles is 56 minus this."""
    return 28 + sum(jobs.RATES) - 2 * sum(jobs.RATES[i] for i in t)


def swaps(p):
    """Minimum number of transpositions, allowing reuse of positions."""
    visited = set()
    count = len(p)
    for i in range(len(p)):
        if i not in visited:
            count -= 1
            while i not in visited:
                visited.add(i)
                i = p[i]
    return count


def separate(p):
    return all(p[p[i]] == i for i in ROLES)


def move(p, t):
    return tuple(sorted(p[i] for i in t))


@lru_cache(maxsize=1)
def maps():
    return {p: {t: move(p, t) for t in TRIPLES} for p in permutations(ROLES)}


def legal(group, width):
    """Read literal actions under original and v65 names, for both tariffs."""
    names = group["names"]

    def in_old_letters(job):
        return {marked("".join(code[jobs.NAMES.index(x)] for x in names)): value
                for code, value in jobs.feasible(job).items()}

    result = []
    for changed in (False, True):
        job = jobs.task(group, item=dict(width=width, changed=changed))
        before = in_old_letters(job)
        after = in_old_letters(presentation(group, job, 1, 0))
        require(len(before) == width and set(before) <= set(jobs.TRIPLES))
        require(all(v == (fee(t) if changed else 56 - fee(t)) for t, v in before.items()))
        require(after == {move(EXCHANGE, t): v for t, v in before.items()})
        result.append(frozenset(before))
    require(result[0] == result[1])
    return result[0]


def signature(f, t):
    """Sorted counts of valid triples containing each vertex and pair of t."""
    return tuple(tuple(sorted(sum(set(m).issubset(q) for q in f)
                              for m in combinations(t, n))) for n in (1, 2))


def lost(f, p):
    """Previously legal literal triples that now fail. Gains are equally many."""
    a = maps()[p]
    return sum(a[t] not in f for t in f)


def minimum_costs(f, candidates, disjoint):
    best = {}
    for p in candidates:
        t = maps()[p][A]
        if t in f and (not disjoint or separate(p)):
            c = fee(t)
            best[c] = min(best.get(c, 7), swaps(p))
    return best


@lru_cache(maxsize=1)
def endpoints():
    return frozenset(p for p, image in maps().items() if image[A] == B)


@lru_cache(maxsize=None)
def symmetries(f):
    return frozenset(p for p, image in maps().items()
                     if image[A] in f and all(image[t] in f for t in f))


@lru_cache(maxsize=None)
def costs(f, whole):
    candidates = symmetries(f) if whole else maps()
    result = minimum_costs(f, candidates, True)
    require(result == minimum_costs(f, candidates, False))
    return result


def hist(values):
    return dict(sorted(Counter(map(str, values)).items()))


def by_width(families):
    width, = {len(f) for f in families}
    require(all(A in f and (B in f) == (width > 1) for f in families))
    autos = [symmetries(f) for f in families]
    if width > 1:
        require(all(fee(t) + fee(maps()[p][t]) == 56
                    for f in families for p in symmetries(f) & endpoints() for t in f))
    out = dict(sheets=len(families), distinct_families=len(set(families)),
               old_accepted_per_sheet=width * factorial(3) * factorial(4),
               preserving_per_sheet=hist(map(len, autos)),
               preserving_to_B_per_sheet=hist(len(s & endpoints()) for s in autos),
               lost_v65=hist(lost(f, EXCHANGE) for f in families),
               v65_old_bill=fee(B) if width > 1 else "rejected")
    if width > 1:
        out["signature_check"] = obstruction(families)
        out["least_lost_to_B"] = hist(min(lost(f, p) for p in endpoints()) for f in families)
    for key, whole in (("old_only", False), ("preserve_all", True)):
        plans = [costs(f, whole) for f in families]
        out[key] = dict(
            minimum_swaps_by_bill={
                str(c): hist(r.get(c, "unreachable") for r in plans) for c in range(22, 35, 2)},
            lowest_bill=hist(min(r) for r in plans),
            fewest_swaps_to_save=hist(min((n for c, n in r.items() if c < 34),
                                          default="unreachable") for r in plans))
    return out


def distance_profile(f, t):
    return sorted(len(set(t) - set(q)) for q in f)


def obstruction(families):
    """Necessary invariants. Check sufficiency only over the finite bank."""
    counts = Counter()
    for f in families:
        same_vertex, same_pair = (x == y for x, y in zip(signature(f, A), signature(f, B)))
        possible = bool(endpoints() & symmetries(f))
        require(possible == (same_vertex and same_pair))
        counts["both_match"] += int(possible)
        counts["pairs_differ"] += int(not same_pair)
        counts["vertices_differ"] += int(not same_vertex)
        counts["both_differ"] += int(not same_vertex and not same_pair)
        require(distance_profile(f, A) == distance_profile(f, B))
    return dict(families=len(families), **counts)


def together(pairs):
    """One numerical permutation for all multi-solution widths in a sheet."""
    # These two exchange A and B within amount classes, keeping the fifth
    # role fixed. Both also reflect the tariff on all 20 compatible triples.
    two = frozenset(p for p in endpoints() if separate(p) and p[5] == 6)
    require(len(two) == 2 and EXCHANGE in two)
    require(all(fee(t) + fee(move(p, t)) == 56 for p in two for t in jobs.TRIPLES))
    small = symmetries(frozenset((A, B)))
    coverage = Counter()
    both = Counter()
    losses = []
    small_loss = {p: lost(frozenset((A, B)), p) for p in endpoints()}
    for f, g in pairs:
        left, right = symmetries(f) & endpoints(), symmetries(g) & endpoints()
        joint = left & right & small
        require(joint == left & right and joint <= two)
        coverage.update(joint)
        if joint:
            both["joint"] += 1
        elif left and right:
            both["incompatible"] += 1
        elif left:
            both["eight_only"] += 1
        elif right:
            both["sixteen_only"] += 1
        else:
            both["neither"] += 1
        loss = {p: lost(f, p) + lost(g, p) + small_loss[p] for p in endpoints()}
        least = min(loss.values())
        require(least == min(loss[p] for p in two))
        losses.append(least)
    return dict(pairs=len(pairs), feasibility=dict(both), least_combined_loss=hist(losses),
                fixed_v65=coverage[EXCHANGE], best_fixed=max(coverage.values(), default=0),
                fixed_by_matching=sorted(coverage[p] for p in two),
                individually_chosen=both["joint"])


def calculate():
    require(len(endpoints()) == 144 and EXCHANGE in endpoints())
    require(Counter(a[A] for a in maps().values()) == {t: 144 for t in TRIPLES})
    sheets = [{w: legal(group, w) for w in jobs.WIDTHS} for group in replica()["schedule"]]
    require(len(sheets) == 32)
    panels = {str(w): by_width([s[w] for s in sheets]) for w in jobs.WIDTHS}
    actual = [(s[8], s[16]) for s in sheets]
    _, choices = jobs.bank()
    # Distinct ordered pairs of legal families, dropping repeated volume realizations.
    bank = {(frozenset(x), frozenset(y)) for _, x, y in choices}
    require(set(actual) <= bank)
    return dict(kind="public_rollup_name_permutations_no_model_responses",
                permutations=len(maps()), to_B=len(endpoints()),
                to_B_three_pairs=sum(map(separate, endpoints())),
                frozen=panels, same_map_across_widths=together(actual),
                bank=dict(eight=obstruction({f for f, _ in bank}),
                          sixteen=obstruction({g for _, g in bank}),
                          same_map_across_widths=together(bank)))


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
