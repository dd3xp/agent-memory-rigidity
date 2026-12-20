"""Offline observability and delivery controls for the v20 acquisition interface."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .acquisition_design import ARMS, _snapshot, assignments, qualify, snapshots, variant
from .route_breadth import fork
from .runner import load, save
from .semantic_design import RECIPE
from .split_release import PAIRS, STREAMS, build
from .split_tools import INSPECT, menu


def commands(task, orders):
    row, = menu(task)
    reads = [["read", f] for f in row["artifacts"]]
    return [*reads, [row["kind"], *orders], ["publish"]]


def check(root, layout, learning_bytes):
    result = qualify(root / "qualification", layout, learning_bytes)
    fixed = snapshots(root / "reference")
    checks = Counter()
    for item in assignments():
        h = item.lesson.owner
        for i, seed in enumerate(item.lesson.seeds, 1):
            original, legacy = fixed[h, i]
            seen = original.catalog is not None
            facts = legacy.content["historical_facts"]
            bodies = {arm: set() for arm in ARMS}
            for k, orders in enumerate(PAIRS):
                twin = build(root / "mirrors" / str(seed) / str(k), seed, seed+37, "distinct", 1, orders)
                if seen:
                    twin.apply([[INSPECT]])
                req = _snapshot(twin, facts, h, i)
                if orders == item.lesson.orders and req.payload_sha256 != legacy.payload_sha256:
                    raise ValueError("Original state not among twins")
                for arm in ARMS:
                    bodies[arm].add(variant(req, arm, "control").payload_sha256)
                for selected in PAIRS:
                    trial = fork(twin)
                    trial.apply(commands(trial, selected))
                    if trial.published != (selected == orders):
                        raise ValueError("Order cannot be identified by a physical publication")
                    checks["physical_submissions"] += 1
                if seen:
                    rule = twin.catalog["current_view_contract"]
                    selected = tuple(RECIPE[rule[stream]] for stream in STREAMS)
                    if selected != orders:
                        raise ValueError("Current catalog cannot solve the visible task")
                    checks["catalog_solvable"] += 1
                checks["worlds"] += 1
            if {len(v) for v in bodies.values()} != {4 if seen else 1}:
                raise ValueError("Interface accidentally exposed or hid a contract")
            checks["four_inputs" if seen else "one_input"] += 1
    return dict(**result, controls=dict(checks))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("learning", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as td:
        save(args.output, check(Path(td), load(args.plan), args.learning.read_bytes()))
