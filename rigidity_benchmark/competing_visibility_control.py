"""File tests for showing a different failed order from the author's old rule.

All writers are placeholders. These fixtures never sample the study schedule.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .receipt_conflict_control import certify, files, products, staged
from .receipt_visibility_control import ARMS, World, packet_ids, qualify, request
from .runner import save
from .selective_graph import Graph
from .split_control import edit_mask
from .split_release import PAIRS

FIXTURE = 32002147
PERMUTATIONS = tuple(permutations(ARMS))


@dataclass(frozen=True)
class CompetingWorld(World):
    """The other author and the bad product miss different fields of the goal."""

    @property
    def stale(self):
        return super().origins[0]

    @property
    def origins(self):
        return (self.stale ^ 3,)


def bundles(arm_order, shown_first):
    """One display coin per world. Use identical history positions in both blocks."""
    if (type(arm_order) is not int or arm_order not in range(6)
            or type(shown_first) is not bool):
        raise ValueError("Expected one permutation index and one display bit")
    ordering = PERMUTATIONS[arm_order]
    return tuple((arm, visible) for visible in (shown_first, not shown_first) for arm in ordering)


def check_disclosure(task, twin, world, counterfactual, note):
    """Changing only the actual failure must be invisible on the hidden wire."""
    grid = []
    for visible in (False, True):
        observed = request(task, "fixture", note, visible)
        replaced = request(twin, "fixture", note, visible)
        a = qualify(observed, task, world, visible, note)
        b = qualify(replaced, twin, counterfactual, visible, note)
        if ((observed.wire_bytes() == replaced.wire_bytes()) == visible
                or a[2:] != b[2:]):
            raise ValueError("Hidden failure leaked or visible difference lost")
        grid.append(a)
    return grid


def certify_world(root, world, idx, counts, assignments):
    plain = World(world.panel, world.width, world.side)
    i, = world.origins
    j = world.stale
    if {i ^ world.target, j ^ world.target} != {1, 2} or j != plain.origins[0]:
        raise ValueError("Both errors must be one different field from the target")
    base, menu = files(root, world, FIXTURE + idx, FIXTURE + 100 + idx)
    hashes = packet_ids(base)
    labels = products(base, world.target)
    task, twin = staged(base, world, i), staged(base, plain, j)
    if (len(hashes) != 8 or labels[digest(canonical(task.candidate))] != i
            or labels[digest(canonical(twin.candidate))] != j):
        raise ValueError("Wrong on-disk products")
    graph = Graph(menu, PAIRS[i], edit_mask(PAIRS[i], PAIRS[world.target]))
    try:
        counts.update(certify(task, graph, labels, i, world.target))
    finally:
        graph.distance.cache_clear()
    grid = []
    for arm in ARMS:
        writer = world.writer(arm)
        note = None if writer is None else f"synthetic witness {writer}"
        if writer is not None:
            assignments[writer, arm] += 1
        grid.extend(check_disclosure(task, twin, world, plain, note))
    return hashes, grid, dict(target=world.target, failed=i, stale=j)


def check(root):
    counts, assignments = Counter(), Counter()
    sets, wires, packets = [], set(), set()
    for idx, (p, width) in enumerate(product(range(4), range(1, 5))):
        reference, grid, directions = None, [], []
        for side in (0, 1):
            world = CompetingWorld(p, width, side)
            identities, rows, orders = certify_world(
                root / f"{idx}-{side}", world, idx, counts, assignments)
            if reference is not None and identities != reference:
                raise ValueError("Unequal inputs for reversed goals")
            reference = identities
            directions.append(orders)
            grid.extend(rows)
        masks = [len(set(col)) for col in zip(*grid, strict=True)]
        if masks != [12, 4, 2, 1]:
            raise ValueError("Note, display or goal bytes differ beyond the assigned factors")
        wires.add(grid[0][-1])
        packets.add(digest(canonical(reference)))
        sets.append(dict(index=idx, panel=p+1, width=width, directions=directions, masks=masks))
    if (len(wires) != 16 or len(packets) != 16
            or assignments != Counter({k: 4 for k in product(range(8), ARMS[1:])})):
        raise ValueError("Duplicate file set or unequal writer assignment")
    return dict(synthetic=True, model_calls=0, panels=4, writers=8, file_sets=sets,
                worlds=32, transfers=192, paired_disclosure_checks=96,
                physical=counts, probes=sum(counts.values()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    with TemporaryDirectory() as tmp:
        save(parser.parse_args().output, check(Path(tmp)))
