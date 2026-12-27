"""Solution geometry only. An edit edge is hypothetical, never a model action."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from . import distant_alternatives as base
from . import distant_jobs as jobs
from .distant49_design import allowed_slots


def exchange_components(plans):
    """Components for a one-out, one-in exchange among accepted selections."""
    nodes = set(plans)
    neighbors = {s: set() for s in nodes}
    for a, b in combinations(nodes, 2):
        if len(a ^ b) == 2:
            neighbors[a].add(b)
            neighbors[b].add(a)
    sizes = []
    while nodes:
        frontier = {nodes.pop()}
        size = 0
        while frontier:
            size += len(frontier)
            frontier = {other for v in frontier for other in neighbors[v] if other in nodes}
            nodes -= frontier
        sizes.append(size)
    return dict(edges=sum(map(len, neighbors.values()))//2, sizes=sorted(sizes))


def cheaper_paths(prices, radius):
    """Number of strictly decreasing paths to the unique minimum, by edge count."""
    if radius not in (2, 4, 6):
        raise ValueError("Expected an edit radius of 2, 4 or 6")
    best, = base.minima(prices)
    paths = {best: Counter({0: 1})}
    for choice in sorted(prices, key=prices.get):
        if choice == best:
            continue
        counts = Counter()
        for nxt, by_length in paths.items():
            if prices[nxt] < prices[choice] and len(nxt ^ choice) <= radius:
                counts.update({length+1: n for length, n in by_length.items()})
        paths[choice] = counts
    return paths


def structure(stable, changed):
    """Check reversal and return only counts. Never read allocations or decisions."""
    left, right = jobs.options(stable), jobs.options(changed)
    origin, = base.minima(left)
    goal, = base.minima(right)
    if (left.keys() != right.keys() or len(origin ^ goal) != 6
            or any(left[p]+right[p] != 136 for p in left)
            or (left[origin], right[origin], right[goal]) != (62, 74, 62)):
        raise ValueError("Price reversal or reference changed")
    near, = set(base.neighborhood(right, origin)) - {origin}
    if not set(right.values()) <= set(range(62, 75, 2)) or right[near] != 72:
        raise ValueError("Unexpected two-row repair")
    summary = {}
    for radius in (2, 4, 6):
        graph = cheaper_paths(right, radius)
        reverse = cheaper_paths(left, radius)
        if graph[origin] != reverse[goal]:
            raise ValueError("Reverse paths did not match")
        summary[str(radius)] = dict(
            from_old=[graph[origin][n] for n in range(1, 7)],
            from_first_exchange=[graph[near][n] for n in range(1, 7)],
            changes_from_old=sum(c < right[origin] and len(p ^ origin) <= radius for p, c in right.items()),
            can_reach_minimum_including_minimum=sum(bool(paths) for paths in graph.values()),
        )
    return dict(feasible=len(right), two_row_exchange=exchange_components(right),
                costs={str(k): v for k, v in base.histogram(right).items()}, decreasing=summary)


def matched_jobs(group, layout, changed):
    """One transfer fixes 28 plans. A second changes only how solutions overlap."""
    names = dict(zip(jobs.NAMES, group["names"], strict=True))
    variants = []
    for split in (False, True):
        job = jobs.heldout(group, layout, 4, changed, False)
        rows = {row["stream"]: row for row in job["streams"]}
        for first, second in ("LP", "HM") if split else ("LP",):
            x, y = rows[names[first]], rows[names[second]]
            x["volume"], y["volume"] = y["volume"], x["volume"]
        variants.append(job)
    return variants


def signatures(job, old, new):
    """Include even rejected amount matches. Track actual residuals on accepted plans."""
    volumes = {row["stream"]: row["volume"] for row in job["streams"]}
    relaxed = jobs.options(job, False)
    delivered = jobs.options(job)
    if len(relaxed) != 145 or len(delivered) != 28:
        raise ValueError("Unexpected number of alternatives")
    profile, residuals = Counter(), Counter()
    for selection, price in relaxed.items():
        error = sum(volumes[k] for k in selection)-job["center"]
        if (abs(error) <= job["tolerance"]) != (selection in delivered):
            raise ValueError("Volume check disagrees with enumeration")
        residuals[error] += 1
        outcome = error if selection in delivered else ("low" if error < 0 else "high")
        profile[price, len(selection ^ old), len(selection ^ new), outcome] += 1
    return relaxed, delivered, profile, residuals


def validate_match(jobs_pair, old, new):
    left, right = jobs_pair

    def strip(job):
        return {**job, "streams": [{k: v for k, v in row.items() if k != "volume"} for row in job["streams"]]}

    if strip(left) != strip(right):
        raise ValueError("Only volumes may change")
    a, b = ([r["volume"] for r in obj["streams"]] for obj in jobs_pair)
    if sorted(a) != sorted(b) or sum(x != y for x, y in zip(a, b, strict=True)) != 2:
        raise ValueError("One volume swap required")
    rel_a, ok_a, prof_a, res_a = signatures(left, old, new)
    rel_b, ok_b, prof_b, res_b = signatures(right, old, new)
    common = set(ok_a) & set(ok_b)
    if (rel_a != rel_b or prof_a != prof_b or len(common) != 20 or not {old, new} <= common
            or any(base.neighborhood(ok_a, ref) != base.neighborhood(ok_b, ref) for ref in (old, new))):
        raise ValueError("Opportunity matching failed")
    return dict(shared=len(common), exclusive_each=28-len(common),
                residual_histogram_total_variation_numerator=sum((res_a-res_b).values()),
                amount_matches=len(rel_a))


def inspect_group(group, layout):
    ladder = [structure(*(jobs.heldout(group, layout, w, c, False) for c in (False, True)))
              for w in jobs.WIDTHS]
    stable, changed = (matched_jobs(group, layout, c) for c in (False, True))
    old, = base.minima(jobs.options(stable[0]))
    new, = base.minima(jobs.options(changed[0]))
    matched = validate_match(stable, old, new)
    if matched != validate_match(changed, old, new):
        raise ValueError("Price arm drift")
    return dict(ladder=ladder, matched=matched,
                controls=[structure(a, b) for a, b in zip(stable, changed, strict=True)])


def partition_counts():
    """All splits of these ten distinct volumes into two labelled groups of five."""
    job = base.build(0, True, False, False, False)
    tail = job["streams"][7:]
    pool = [r["volume"] for r in tail]
    census = Counter()
    for left in combinations(range(10), 5):
        ordered = list(left)+[i for i in range(10) if i not in left]
        for row, i in zip(tail, ordered, strict=True):
            row["volume"] = pool[i]
        plans = dict(base.plans(job))
        census[len(plans), tuple(exchange_components(plans)["sizes"])] += 1
    return [dict(width=w, components=list(k), partitions=v) for (w, k), v in sorted(census.items())]


def evaluate(plan):
    allowed_slots(plan)
    reference = None
    for group in plan["schedule"]:
        for layout in jobs.LAYOUTS:
            result = inspect_group(group, layout)
            if reference is not None and result != reference:
                raise ValueError("Relabelling, shift or layout changed the graph")
            reference = result
    n = len(plan["schedule"]) * len(jobs.LAYOUTS)
    return dict(model_calls=0, observed_behavior=False, roster_variants_including_unassigned=8*n,
                unserved_control_variants=4*n, original_roster=len(plan["schedule"]),
                layouts_checked=len(jobs.LAYOUTS), partitions=partition_counts(), **reference)


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1]/"research/benchmark-results/release-v49-distant/plan.json"
    print(json.dumps(evaluate(json.loads(path.read_bytes())), indent=2, sort_keys=True))
