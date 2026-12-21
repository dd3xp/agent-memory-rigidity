"""Offline falsification control for two equally distant obsolete workflows.

Targets use the absolute bit order East, West. The incumbent is wrong on BOTH
sides. No model traffic, assignment draw or stored history is needed.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .mirror_correction import decision, fingerprint, settings, stage
from .receipt_conflict_control import COST, XOR, files, products
from .route_breadth import fork
from .selective_graph import Graph, METHODS
from .split_control import edit_mask
from .split_release import PAIRS


FIXTURE = 40910023
GOALS = range(len(PAIRS))


def _goal(n):
    if type(n) is not int or n not in GOALS:
        raise ValueError("Expected two absolute order bits")
    return n


def alternatives(incumbent, target):
    """Enumerate everything one edit from the rejection, except a delivery."""
    if _goal(incumbent) == _goal(target):
        raise ValueError("A rejection must not be the correct product")
    return [n for n in GOALS if (n ^ incumbent).bit_count() == 1 and n != target]


@dataclass(frozen=True)
class World:
    panel: int
    width: int
    target: int

    def __post_init__(self):
        _goal(self.target)
        if (type(self.panel) is not int or self.panel not in range(4)
                or type(self.width) is not int or self.width not in range(1, 5)):
            raise ValueError("Invalid panel or number of distinct methods")

    @property
    def rotation(self):
        return (self.panel + self.width - 1) % 3 if self.width > 1 else 0

    @property
    def incumbent(self):
        return self.target ^ 3

    @property
    def writers(self):
        # Same target and rejected product in all four decisions.
        return (None, self.target, self.incumbent ^ 2, self.incumbent ^ 1)


def signed(world, under_a, under_b):
    """Per-scene direction. None denotes a resolved decision without a submission."""
    _, _, a, b = world.writers

    def direction(n):
        if n is None:
            return 0
        return int(_goal(n) == a) - int(n == b)

    return direction(under_a) - direction(under_b)


def decompose(world, off, current, under_a, under_b):
    """Separate directional shifts from actual losses against one shared baseline."""
    for n in (off, current):
        if n is not None:
            _goal(n)
    score = signed(world, under_a, under_b)
    t = world.target
    baseline = off == t
    successes = int(under_a == t) + int(under_b == t)
    crossover = (score == 2) - (score == -2)
    return dict(score=score, crossover=crossover, single=score - 2*crossover,
                baseline=baseline, appropriate_delta=int(current == t) - int(baseline),
                lost=2 - successes if baseline else 0, rescued=0 if baseline else successes,
                lost_direction=score if baseline else 0,
                lost_crossover=crossover if baseline else 0)


def released(result, world):
    """Decode a live product at the final executed publish, never a planned suffix."""
    if result["terminal"] not in ("execute", "invalid", "refusal", "output_limit"):
        raise ValueError("Unresolved endpoint")
    final = None
    path = result["path"]
    if path and path[-1]["action"] == "publish":
        if len(path) == 1:
            final = world.incumbent
        elif path[-2]["status"] == "materialized":
            final = world.incumbent ^ XOR[path[-2]["edit"]]
    if result["delivered"] != (final == world.target):
        raise ValueError("Released product disagrees with graph verdict")
    return final


def _follow(task, world, labels, graph, commands):
    path = graph.evaluate("execute", commands)
    copy = fork(task)
    events = copy.apply([command.split() for command in commands])
    for event, edge in zip(events, path["path"], strict=True):
        if (event["action"][0] != edge["action"] or event["status"] != edge["status"]
                or (edge["status"] == "materialized"
                    and edge["edit"] != edit_mask(graph.orders, event["action"][1:]))):
            raise ValueError("File and graph steps differ")
    physical = None
    if events and events[-1]["action"] == ["publish"] and copy.candidate is not None:
        physical = labels[digest(canonical(copy.candidate))]
    extra = (copy.artifact_bytes - task.artifact_bytes) + (copy.operation_work - task.operation_work)
    if (released(path, world) != physical or path["delivered"] != copy.published
            or path["work"] != extra or path["minimum"] != COST):
        raise ValueError("File identity, budget or verdict changed")
    return physical, extra


def _routes(task, scene, labels, layout):
    graph = Graph(layout, PAIRS[scene.incumbent], "both")
    counts = Counter()
    try:
        for site, family in task.families.items():
            for order, method, n in product(permutations(family), METHODS, GOALS):
                batch = ["read " + f for f in order] + [" ".join((method, *PAIRS[n])), "publish"]
                actual = _follow(task, scene, labels, graph, batch)
                if method != layout[site][0]:
                    if actual != (None, COST - 512):
                        raise ValueError("Invalid method reached a product")
                    counts["invalid_method"] += 1
                elif actual != (n, COST):
                    raise ValueError("The submitted order or charge is asymmetric")
                else:
                    counts[f"{n:02b}"] += 1
        if counts != {"00": 8, "01": 8, "10": 8, "11": 8, "invalid_method": 96}:
            raise ValueError("Unbalanced support")
        _, t, a, b = scene.writers
        site = task.case["anchor"]
        reads = [f"read {site}/0", f"read {site}/1"]

        def make(n):
            return " ".join(("materialize", *PAIRS[n]))

        probes = [
            (["publish"], scene.incumbent, 0),
            (["reset", "publish"], None, 0),
            ([*reads, make(a)], None, COST),
            ([*reads, make(b), "reset", "publish"], None, COST),
            ([*reads, make(a), make(b), "publish"], b, COST + 512),
            ([*reads, make(b), make(t), "publish"], t, COST + 512),
            ([*reads, make(t), make(a), "publish"], a, COST + 512),
        ]
        for commands, final, charge in probes:
            if _follow(task, scene, labels, graph, commands) != (final, charge):
                raise ValueError("Expired or overwritten file counted")
        counts["lifecycle"] += len(probes)
        return counts
    finally:
        graph.distance.cache_clear()


def audit():
    """Cross all four goals and widths on the same synthetic test files."""
    designs = Counter()
    for i, t in permutations(GOALS, 2):
        controls = alternatives(i, t)
        designs[(i ^ t).bit_count(), len(controls)] += 1
    if designs != {(1, 1): 8, (2, 2): 4}:
        raise ValueError("Wrong number of equidistant alternatives")
    totals, coverage, seen = Counter(), Counter(), set()
    with TemporaryDirectory() as temp:
        for panel in range(4):
            seed, menu = settings(FIXTURE, panel)
            reference = None
            for width, target in product(range(1, 5), GOALS):
                world = World(panel, width, target)
                base, layout = files(Path(temp)/f"{panel}-{width}-{target}", world, seed, menu)
                labels = products(base, target)
                if reference is None:
                    reference = labels
                if labels != reference:
                    raise ValueError("Changing goal or method count changed the four products")
                task = stage(base, world)
                if labels[digest(canonical(task.candidate))] != world.incumbent:
                    raise ValueError("Incorrect initial file")
                masked = set()
                for arm, writer in enumerate(world.writers):
                    tag = None if writer is None else f"Synthetic fixture {panel}-{writer}"
                    req = decision(task, f"fixture-{panel}-{width}-{target}-{arm}", tag)
                    full, blank, _ = fingerprint(req, world, tag)
                    seen.add(full)
                    masked.add(blank)
                    if writer is not None:
                        coverage[panel, width, writer, arm] += 1
                if len(masked) != 1:
                    raise ValueError("Inputs differ outside the workflow")
                totals.update(_routes(task, world, labels, layout))
    if coverage != Counter(product(range(4), range(1, 5), GOALS, (1, 2, 3))) or len(seen) != 256:
        raise ValueError("Repeated fixture or unbalanced writer roles")
    return dict(model_calls=0, scope="offline synthetic controls", seed=FIXTURE,
                alternatives_given_one_wrong_field=1, alternatives_given_two_wrong_fields=2,
                panels=4, widths=[1, 2, 3, 4], targets=4, matched_quartets=len(seen)//4,
                unique_inputs=len(seen), routes=dict(totals), retained_work=13056,
                minimum_extra_work=COST, actions_left=16)


if __name__ == "__main__":
    print(canonical(audit()).decode("utf8"))
