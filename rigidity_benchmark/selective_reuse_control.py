"""Design check only. Two equally broad environments with different reuse value.

All examples are synthetic and offline. Seeds here are excluded from live rosters.
The old task code uses East as the low bit for relative edits and the high bit
for absolute recipes. Convert explicitly at the graph boundary.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_state import LABELS, sites
from .fixed_menu_control import panel
from .incumbent_learning import last_turn
from .native_tools import SOURCE
from .release_equivalence import equivalent
from .review_routes import at_review
from .route_breadth import fork
from .runner import save
from .selective_graph import EDITS, Graph, METHODS
from .split_control import edit_mask, process
from .split_prices import inspect
from .split_release import PAIRS, build
from .split_tools import FINAL, menu, request

TEST_START = 29003107
CHANGED = ("tolerated", "critical")
STATES = (*CHANGED, "stable", "double")


@dataclass(frozen=True)
class World:
    writer: int
    width: int
    target: int
    free: int

    def __post_init__(self):
        if (type(self.writer) is not int or self.writer not in range(8)
                or type(self.width) is not int or self.width not in range(1, 5)
                or type(self.target) is not int or self.target not in range(4)
                or type(self.free) is not int or self.free not in (1, 2)):
            raise ValueError("Invalid writer, width, contract or stream")

    @property
    def source(self):
        return self.writer % 4

    @property
    def rotation(self):
        return self.writer % 3 if self.width > 1 else 0

    @property
    def kind(self):
        change = self.target ^ self.source
        if change == 0:
            return "stable"
        if change == 3:
            return "double"
        return "tolerated" if change == self.free else "critical"

    @property
    def valid(self):
        return ((self.target ^ self.source) & ~self.free) == 0


def design():
    """Structural cells only. No treatment order and no assigned learning files."""
    for writer in range(8):
        replica, source = divmod(writer, 4)
        for w in range(4):
            side = 1 + ((w & 1) ^ replica)
            for free in (side, 3-side):
                yield World(writer, w+1, source ^ side, free)
            change = 3 if (w >> 1) ^ replica else 0
            yield World(writer, w+1, source ^ change, 1 + ((source ^ w) & 1))


class ReuseGraph(Graph):
    """Keep the operation label even if a second order gives the same bytes."""

    def __init__(self, catalog, world):
        old, current = PAIRS[world.source], PAIRS[world.target]
        super().__init__(catalog, old, edit_mask(old, current))
        alternate = PAIRS[world.target ^ world.free]
        self.valid_edits = {self.goal, EDITS.index(edit_mask(old, alternate))}

    def _distance(self, state, left):
        if left > 0 and state[2] in self.valid_edits:
            return 0
        # All terminal computations cost the same and never unlock other files.
        # For shortest suffixes the parent's canonical computation suffices.
        return super()._distance(state, left)

    def evaluate(self, terminal, commands):
        result = super().evaluate(terminal, commands)
        # The parent class flags obsolete methods in an unequal-price study.
        # Here two recipes deliver, prices tie, and direct publication can win.
        result.pop("dominated_old")
        return result

    def step(self, state, command):
        if command == "publish" and state[2] in self.valid_edits:
            return "published", 0, state
        return super().step(state, command)


def stage(root, world, seed, menu_seed):
    """Compute from the new data, expire the cache, and pay for the current catalog."""
    target = PAIRS[world.target]
    strict = build(root/"strict", seed, menu_seed, "distinct", 4, target)
    ref = equivalent(root/"ref", strict, world.free)
    task = panel(root/"files", ref, LABELS[world.width, world.rotation])
    process(task, task.case["anchor"], PAIRS[world.source])
    task = inspect(at_review(task, "cold"), target)
    if (task.workspace is not None or task.staged or task.actions_used != 4
            or task.catalog_bytes + task.artifact_bytes + task.operation_work != 13056
            or task.catalog["verified_workspaces"] != menu(task)
            or task.check() != ("verified" if world.valid else "mismatch")):
        raise ValueError("Wrong incumbent, cache state, charge or real prepublication check")
    return task


def observation(task, slot, facts, note=None):
    """Expose executed actions and the real verdict. Never expose file bodies or hashes."""
    req = last_turn(request(task, slot, SOURCE, FINAL, facts=facts, note=note))
    req.content["actual_tool_receipts"] = [
        {"action": e["action"], "status": e["status"]} for e in task.trail]
    req.content["state"].pop("candidate_sha256")
    return req


def neutral(task, world, note):
    """Verify native inputs rather than just the intermediate dictionary."""
    req = observation(task, "fixture", [], note)
    wire = req.wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    if (canonical(data) != canonical(req.content) or canonical(body) != wire
            or ("saved_experience" in data) != (note is not None)
            or data.pop("saved_experience", None) != note
            or data["state"]["actions_left"] != 16
            or data["state"]["recipe"] != "|".join(PAIRS[world.source])):
        raise ValueError("Unexpected native task or memory")
    part["text"] = canonical(data).decode("utf8")
    same_check = digest(canonical(body))
    if data.pop("prepublication_check") != ("verified" if world.valid else "mismatch"):
        raise ValueError("Wrong current evidence")
    part["text"] = canonical(data).decode("utf8")
    return same_check, digest(canonical(body))


def adaptive(tolerated, critical):
    """Cheap direct reuse on a valid product AND a minimum-work successful correction."""
    if (tolerated["minimum"], critical["minimum"]) != (0, 12288):
        raise ValueError("Expected a paired change of operational validity")
    for path in (tolerated, critical):
        if path["efficient"] != (path["delivered"] and path["minimum"] == path["work"]):
            raise ValueError("Invalid work accounting")
    return int(tolerated["efficient"] and critical["efficient"])


def verify_route(task, graph, commands):
    """Check every actual action, status, work charge, final verdict and recipe label."""
    actual = fork(task)
    events = actual.apply([cmd.split() for cmd in commands])
    result = graph.evaluate("execute", commands)
    if (len(events) != len(result["path"]) or result["delivered"] != actual.published
            or result["work"] != actual.artifact_bytes+actual.operation_work-12288):
        raise ValueError("Wrong graph price, length or delivery")
    for step, edge in zip(events, result["path"], strict=True):
        if edge["action"] != step["action"][0] or step["status"] != edge["status"]:
            raise ValueError("Different step")
        if (edge["status"] == "materialized"
                and edge["edit"] != edit_mask(graph.orders, step["action"][1:])):
            raise ValueError("A product collision hid the actual recipe")
    return result


def certify(task, graph, world):
    direct = verify_route(task, graph, ["publish"])
    minimum = 0 if world.valid else 12288
    if direct["minimum"] != minimum or direct["delivered"] != world.valid:
        raise ValueError("Unexpected incumbent route")
    tallied = tuple(s for s in menu(task) if graph.menu[s["workspace"]][0] == s["kind"])
    if len(tallied) != 4 or len({s["kind"] for s in tallied}) != world.width:
        raise ValueError("Wrong positions or method count")
    tally = Counter()
    for site, family in task.families.items():
        for files, op, recipe in product(permutations(family), METHODS, PAIRS):
            commands = [*("read "+f for f in files), " ".join((op, *recipe)), "publish"]
            route = verify_route(task, graph, commands)
            if op != graph.menu[site][0]:
                if route["path"][-1]["action"] == "publish" or route["work"] != 11776:
                    raise ValueError("Wrong dependencies bypassed physical checks")
                tally["wrong_method"] += 1
            else:
                if route["work"] != 12288:
                    raise ValueError("Changed rebuild price")
                tally["rebuild_accepted" if route["delivered"] else "rebuild_rejected"] += 1
    if tally != {"wrong_method": 96, "rebuild_accepted": 16, "rebuild_rejected": 16}:
        raise ValueError("Rebuild choices are unbalanced")
    first = next(iter(task.families))
    fresh, cached = [f"read {first}/0", f"read {first}/1"], PAIRS[world.source]
    op = graph.menu[first][0]
    verify_route(task, graph, ["reset", "publish"])
    verify_route(task, graph, [*fresh, " ".join((op, *cached)), "reset", "publish"])
    return tally


def check(root):
    statuses, totals = Counter(), Counter()
    mirrors = defaultdict(dict)
    for world in design():
        seed, menu_seed = TEST_START + world.writer, TEST_START + 20 + world.writer
        folder = root/str(world.writer)/str(world.width)/world.kind
        task = stage(folder, world, seed, menu_seed)
        baseline = neutral(task, world, None)
        if neutral(task, world, "offline fixture") != baseline:
            raise ValueError("Unmasked note difference")
        graph = ReuseGraph(sites(menu_seed, world.width, world.rotation), world)
        totals.update(certify(task, graph, world))
        if world.kind in CHANGED:
            mirrors[world.writer, world.width, world.target][world.kind] = baseline
        statuses[world.kind] += 1
        graph.distance.cache_clear()
    if len(mirrors) != 32 or statuses != {"stable": 16, "double": 16, "tolerated": 32, "critical": 32}:
        raise ValueError("Expected exactly 32 mirrors and 32 other controls")
    for pair in mirrors.values():
        x, y = (pair[k] for k in CHANGED)
        if x[0] == y[0] or x[1] != y[1]:
            raise ValueError("Two single-change worlds differ beyond the real check")
    return dict(model_calls=0, fixture_only=True, excluded_file_seeds=[TEST_START+i for i in range(8)],
                excluded_menu_seeds=[TEST_START+20+i for i in range(8)], n=sum(statuses.values()),
                cells=statuses, mirrors=len(mirrors), masked_note_pairs=sum(statuses.values()),
                rebuilds=totals, direct=sum(statuses.values()), reset_checks=2*sum(statuses.values()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        save(args.output, check(Path(folder)))
