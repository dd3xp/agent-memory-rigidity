"""Offline sensitivity analysis of repeated strict one-swap edits.

No requests or new observations. Run from the repository root with
python -B -m research.paper.descent. Only the order-level marginals
already released in transfer-checks.json are needed for the cost bounds.
"""

from collections import Counter
from collections.abc import Mapping
import json
from pathlib import Path

from research.paper.exchange_guard import checked, enumerate_plans, exchanges
from rigidity_benchmark import awm64_design as design
from rigidity_benchmark import openness47_design as jobs


def descent(cost: Mapping[str, int], start: str) -> dict:
    """Sweep the DAG. Each edge strictly reduces cost and exchanges one item."""
    distance = {}
    terminal = {}
    for v in sorted(cost, key=cost.get):
        choices = [u for u in cost if cost[u] < cost[v] and exchanges(u, v) == 1]
        # Cheapest reachable bill, then fewest steps to that bill.
        distance[v] = min([(cost[v], 0)] + [(distance[u][0], distance[u][1] + 1)
                                           for u in choices])
        if not choices:
            terminal[v] = {cost[v]}
            continue
        # Take the best immediate drop and retain every tied continuation.
        best = min(cost[u] for u in choices)
        terminal[v] = set().union(*(terminal[u] for u in choices if cost[u] == best))
    bill, steps = distance[start]
    outcomes = terminal[start]
    checked(bill <= min(outcomes) <= max(outcomes) <= cost[start])
    return dict(reachable=bill, steps=steps, best=min(outcomes), worst=max(outcomes))


def summarize(records, switches, gap):
    """Outer bounds over unknown switch locations and greedy tie choices."""
    n = len(records)
    if not 0 <= switches <= n:
        raise ValueError("Switch count outside the observed panel")
    low = sorted(item["old"] - item["worst"] for item in records)
    high = sorted((item["old"] - item["best"] for item in records), reverse=True)
    minimum, maximum = sum(low[:switches]), sum(high[:switches])
    paths = Counter(r["steps"] for r in records if r["reachable"] == r["target"])
    always = sum(r["worst"] == r["target"] for r in records)
    sometimes = sum(r["best"] == r["target"] for r in records)
    checked(always <= sometimes <= sum(paths.values()) <= n)
    return dict(orders=n, shortest_to_optimum={str(k): v for k, v in sorted(paths.items())},
                no_descent_to_optimum=n - sum(paths.values()), greedy_all_ties=always,
                greedy_some_tie_only=sometimes - always, greedy_never=n - sometimes,
                strict_switches=switches, observed_joint_gap=gap,
                savings_bounds=[minimum, maximum], residual_bounds=[gap - maximum, gap - minimum])


def calculate():
    source = Path(__file__).with_name("transfer-checks.json")
    counts = json.loads(source.read_bytes())["complete"]["swap_check"]
    groups = design.replica()["schedule"]
    result = {}
    for width in jobs.WIDTHS:
        if width == 1:
            continue
        cell = counts[str(width)]
        records = []
        for group in groups:
            a, b = (jobs.display(bits, group["names"]) for bits in (jobs.A, jobs.B))
            plans = enumerate_plans(jobs.task(group, item=dict(width=width, changed=True)))
            checked(len(plans) == width and plans[a] == 34 and plans[b] == min(plans.values()) == 22)
            checked(sum(c == plans[b] for c in plans.values()) == 1)
            records.append(dict(old=plans[a], target=plans[b], **descent(plans, a)))
        checked(cell["orders"] == len(records))
        # Only the strict switches are priced. At width 2 the extra old choice
        # cannot move. At 8 and 16 every procedure-side old choice is a switch.
        checked(cell["self_old"] == cell["optimal_to_old"] or
                all(r["old"] == r["reachable"] for r in records))
        result[str(width)] = summarize(records, cell["optimal_to_old"], cell["cost"])
    total = sum(r["observed_joint_gap"] for r in result.values())
    bounds = [sum(r["residual_bounds"][i] for r in result.values()) for i in (0, 1)]
    return dict(design="Offline repeated greedy one-swap edits of old proposals",
                changed=result, joint_gap=total, residual_bounds=bounds)


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
