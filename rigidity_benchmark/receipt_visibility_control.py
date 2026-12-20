"""Offline check for the visibility of a failed recipe at matched author and files.

The check result and current contract always remain available. No model adapters.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_syntax import order_request
from .receipt_conflict_control import certify, files, products, staged
from .runner import save
from .selective_graph import Graph
from .selective_reuse_control import observation
from .split_control import edit_mask
from .split_release import PAIRS

FIXTURE = 31002413
EDGES = ((0, 1), (1, 3), (3, 2), (2, 0))
ARMS = ("off", "current", "stale")
HIDDEN = "withheld"


@dataclass(frozen=True)
class World:
    panel: int
    width: int
    side: int

    def __post_init__(self):
        if self.panel not in range(4) or self.width not in range(1, 5) or self.side not in (0, 1):
            raise ValueError("Unbalanced scene")

    @property
    def target(self):
        return EDGES[self.panel][self.side]

    @property
    def origins(self):
        # The other endpoint is the single known-bad product.
        return (EDGES[self.panel][1-self.side],)

    @property
    def rotation(self):
        return (self.panel+self.width) % 3 if self.width > 1 else 0

    def writer(self, arm):
        if arm not in ARMS:
            raise ValueError("Unknown source")
        if arm == "off":
            return None
        return 2*self.panel+(self.side ^ int(arm == "stale"))


def request(task, slot, note, visible):
    """Withhold order arguments in a copy. Keep the bad artifact and verdict."""
    if type(visible) is not bool:
        raise ValueError("Explicit display setting required")
    req = order_request(slot, observation(task, slot, [], note).content)
    data = req.content
    if not visible:
        step = data["actual_tool_receipts"][2]
        step["action"] = [step["action"][0], HIDDEN, HIDDEN]
        data["state"]["recipe"] = HIDDEN+"|"+HIDDEN
    return req


def qualify(req, task, world, visible, note):
    """Check the native body, two separate displays and exact note delivery."""
    wire = req.wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    actions = data["actual_tool_receipts"]
    state = data["state"]
    bad, = world.origins
    shown = PAIRS[bad] if visible else (HIDDEN, HIDDEN)
    if (wire != canonical(body) or canonical(req.content) != canonical(data)
            or state["recipe"] != "|".join(shown) or state["actions_left"] != 16
            or "candidate_sha256" in state or data["historical_facts"] != []
            or len(actions) != 4 or actions[2] != dict(action=["materialize", *shown], status="materialized")
            or data["prepublication_check"] != "mismatch" or task.check() != "mismatch"
            or data["current_catalog"] != task.catalog
            or task.catalog_bytes+task.artifact_bytes+task.operation_work != 13056
            or ("saved_experience" in data) != (note is not None)
            or data.pop("saved_experience", None) != note):
        raise ValueError("Changed file state, disclosure, verdict, note or cost")

    def masked():
        part["text"] = canonical(data).decode("utf8")
        return digest(canonical(body))

    fixed = masked()
    del state["recipe"]
    del actions[2]["action"][1:]
    no_recipe = masked()
    del data["current_catalog"]["current_view_contract"]
    return digest(wire), fixed, no_recipe, masked()


def packet_ids(task):
    return {tag: f["file"]["sha256"] for fileset in task.families.values() for tag, f in fileset.items()}


def check(root):
    writers, totals, all_masks = Counter(), Counter(), set()
    all_files, blocks = set(), []
    for idx, (p, width) in enumerate(product(range(4), range(1, 5))):
        anchor, grid = None, []
        for side in (0, 1):
            world = World(p, width, side)
            bad, = world.origins
            base, layout = files(root/f"s{idx}-{side}", world, FIXTURE+idx, FIXTURE+100+idx)
            packets = packet_ids(base)
            if anchor is not None and packets != anchor:
                raise ValueError("Different files between matched goals")
            anchor = packets
            if len(packets) != 8 or bad ^ world.target not in (1, 2):
                raise ValueError("Invalid packet count or wrong repair distance")
            labels = products(base, world.target)
            task = staged(base, world, bad)
            graph = Graph(layout, PAIRS[bad], edit_mask(PAIRS[bad], PAIRS[world.target]))
            totals.update(certify(task, graph, labels, bad, world.target))
            graph.distance.cache_clear()
            for visible, arm in product((False, True), ARMS):
                author = world.writer(arm)
                note = None if author is None else f"synthetic witness {author}"
                if author is not None:
                    writers[author, arm, visible] += 1
                req = request(task, f"fixture-{idx}-{side}-{visible}-{arm}", note, visible)
                grid.append(qualify(req, task, world, visible, note))
        masks = [len(set(col)) for col in zip(*grid)]
        if masks != [12, 4, 2, 1]:
            raise ValueError("Mismatched note, visibility or goal comparison")
        all_masks.add(grid[0][-1])
        all_files.add(digest(canonical(anchor)))
        blocks.append(dict(panel=p+1, width=width, targets=list(EDGES[p]), masks=masks))
    if (len(all_masks) != 16 or len(all_files) != 16
            or writers != Counter({k: 4 for k in product(range(8), ARMS[1:], (False, True))})):
        raise ValueError("Mismatched files or unbalanced note assignments")
    return dict(offline=True, synthetic=True, model_calls=0, panels=4, file_sets=16,
                transfers=192, writers=8, worlds=32, probes=sum(totals.values()),
                physical=totals, balanced_writers=len(writers)//4, masks=blocks)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as directory:
        save(args.output, check(Path(directory)))
