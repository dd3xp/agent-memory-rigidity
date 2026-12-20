"""Offline fixture for distinguishing a stale note from a failed current product.

No providers or acquisition data. A six-cell scene consists of two wrong
incumbents on identical files, crossed with two note origins and no note.
"""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .diversity_state import LABELS, sites
from .diversity_syntax import order_request
from .fixed_menu_control import panel
from .review_routes import at_review
from .route_breadth import fork
from .runner import save
from .selective_graph import Graph, METHODS
from .selective_reuse_control import observation
from .split_control import edit_mask, process
from .split_prices import inspect
from .split_release import PAIRS, build
from .split_tools import menu

FIXTURE = 30051703
BUDGET = 16
COST = 12288
ARMS = ("off", "aligned", "contrary")
OUTCOMES = ("target", "direct", "repeat", "opposite", "both_wrong", "absent")
# Absolute indices put East in the high bit. Relative graph labels name the stream.
XOR = {"neither": 0, "east": 2, "west": 1, "both": 3}


@dataclass(frozen=True)
class Scene:
    panel_id: int
    target: int
    width: int

    def __post_init__(self):
        if (type(self.panel_id) is not int or self.panel_id not in range(4)
                or type(self.target) is not int or self.target not in range(4)
                or type(self.width) is not int or self.width not in range(1, 5)
                or self.target in self.origins):
            raise ValueError("Need two complementary sources one change away")

    @property
    def origins(self):
        low = self.panel_id % 2
        return low, low ^ 3

    @property
    def rotation(self):
        return (self.panel_id + self.target) % 3 if self.width > 1 else 0

    def writer(self, incumbent, arm):
        if incumbent not in self.origins or arm not in ARMS:
            raise ValueError("Unexpected product or exposure")
        if arm == "off":
            return None
        source = incumbent if arm == "aligned" else incumbent ^ 3
        return self.panel_id*2 + self.origins.index(source)


def scenes():
    for p, width in product(range(4), range(1, 5)):
        for target in ((p % 2) ^ 1, (p % 2) ^ 2):
            yield Scene(p, target, width)


def files(folder, scene, seed, menu_seed):
    ref = build(folder/"strict", seed, menu_seed, "distinct", 4, PAIRS[scene.target])
    base = panel(folder/"files", ref, LABELS[scene.width, scene.rotation])
    expected = sites(menu_seed, scene.width, scene.rotation)
    if ({w["workspace"]: w["kind"] for w in menu(base)} != {k: v[0] for k, v in expected.items()}
            or len(expected) != 4 or len({v[0] for v in expected.values()}) != scene.width):
        raise ValueError("Menu differs from independent layout")
    return base, expected


def products(base, target):
    """Label physical products without inspecting the proposed action strings."""
    labels = {}
    for n, pair in enumerate(PAIRS):
        copy = fork(base)
        process(copy, copy.case["anchor"], pair)
        labels[digest(canonical(copy.candidate))] = n
    if len(labels) != 4 or labels.get(base.case["target_sha256"]) != target:
        raise ValueError("Ambiguous products or target")
    return labels


def staged(base, scene, incumbent):
    """Pay the same four actions and leave a real rejected recipe in view."""
    if incumbent not in scene.origins:
        raise ValueError("Incumbent must be wrong on exactly one side")
    raw = fork(base)
    process(raw, raw.case["anchor"], PAIRS[incumbent])
    task = inspect(at_review(raw, "cold"), PAIRS[scene.target])
    if (task.workspace is not None or task.staged or task.actions_used != 4
            or task.catalog_bytes + task.artifact_bytes + task.operation_work != 13056
            or task.check() != "mismatch" or task.catalog["verified_workspaces"] != menu(task)):
        raise ValueError("The real receipt, cache or initial charge changed")
    return task


def mask(request, incumbent, note):
    """Check Google wire equivalence at the note and incumbent boundaries."""
    wire = request.wire_bytes()
    body = json.loads(wire)
    part = body["contents"][0]["parts"][0]
    data = json.loads(part["text"])
    state = data["state"]
    steps = data["actual_tool_receipts"]
    if (canonical(body) != wire or canonical(data) != canonical(request.content)
            or state["actions_left"] != BUDGET or "candidate_sha256" in state
            or state["recipe"] != "|".join(PAIRS[incumbent])
            or len(steps) != 4 or any(set(e) != {"action", "status"} for e in steps)
            or steps[2] != {"action": ["materialize", *PAIRS[incumbent]], "status": "materialized"}
            or data["prepublication_check"] != "mismatch" or data["historical_facts"] != []
            or ("saved_experience" in data) != (note is not None)
            or data.pop("saved_experience", None) != note):
        raise ValueError("Wrong exposure or receipt")
    part["text"] = canonical(data).decode("utf8")
    fixed_incumbent = digest(canonical(body))
    del state["recipe"]
    del steps[2]["action"][1:]
    part["text"] = canonical(data).decode("utf8")
    return digest(wire), fixed_incumbent, digest(canonical(body))


def classify(result, incumbent, target):
    """Only a live product at an executed publish action can contribute."""
    if target not in range(4) or incumbent not in range(4) or (target ^ incumbent) not in (1, 2):
        raise ValueError("Need a one-side mismatch")
    path = result["path"]
    last = None
    if path and path[-1]["action"] == "publish":
        if len(path) == 1:
            last = incumbent
        elif path[-2]["status"] == "materialized":
            last = incumbent ^ XOR[path[-2]["edit"]]
    if result["delivered"] != (last == target):
        raise ValueError("Graph verdict disagrees with the released order")
    if last is None:
        return "absent"
    if last == incumbent:
        return "direct" if len(path) == 1 else "repeat"
    return {target: "target", incumbent ^ 3: "opposite", target ^ 3: "both_wrong"}[last]


def contrast(off, aligned, contrary):
    """A change in the type of error is not necessarily a forgone delivery."""
    if not all(x in OUTCOMES for x in (off, aligned, contrary)):
        raise ValueError("Unresolved outcome")
    return dict(opposite_shift=int(contrary == "opposite") - int(aligned == "opposite"),
                opposite_vs_off=int(contrary == "opposite") - int(off == "opposite"),
                lost_vs_aligned=int(aligned == "target" and contrary != "target"),
                gained_vs_aligned=int(contrary == "target" and aligned != "target"),
                lost_vs_off=int(off == "target" and contrary != "target"),
                gained_vs_off=int(contrary == "target" and off != "target"),
                error_swap=int(aligned in ("direct", "repeat") and contrary == "opposite"))


def receipt_contrast(east_incumbent, west_incumbent):
    """Hold the absolute note (or its absence) fixed, changing only the failed recipe.

    Count the matching error minus the other single-side error. A fixed East or
    West preference cancels across the two incumbents. Report direct and rebuilt
    copies separately. Each pair contributes between -2 and +2 to the numerator.
    """
    pair = (east_incumbent, west_incumbent)
    if not all(x in OUTCOMES for x in pair):
        raise ValueError("Unresolved receipt pair")
    direct, repeat, opposite = (pair.count(x) for x in ("direct", "repeat", "opposite"))
    return dict(n=2, direct=direct, repeat=repeat, opposite=opposite,
                matching_minus_other=direct + repeat - opposite)


def physical(task, graph, commands, labels, incumbent, target):
    """Require matching step accounting and an independently typed final file."""
    result = graph.evaluate("execute", commands)
    origin = classify(result, incumbent, target)
    copy = fork(task)
    events = copy.apply([c.split() for c in commands])
    for step, edge in zip(events, result["path"], strict=True):
        if (step["action"][0] != edge["action"] or step["status"] != edge["status"]
                or (edge["status"] == "materialized"
                    and edge["edit"] != edit_mask(graph.orders, step["action"][1:]))):
            raise ValueError("Wrong file transition")
    expected = "absent"
    if events and events[-1]["action"] == ["publish"] and copy.candidate is not None:
        n = labels[digest(canonical(copy.candidate))]
        expected = {incumbent: "direct" if len(events) == 1 else "repeat",
                    incumbent ^ 3: "opposite", target: "target", target ^ 3: "both_wrong"}[n]
    if (origin != expected or result["minimum"] != COST or copy.published != result["delivered"]
            or result["work"] != copy.artifact_bytes + copy.operation_work - COST):
        raise ValueError("Wrong work, delivery or product identity")
    return origin, result["work"]


def certify(task, graph, labels, incumbent, target):
    def route(commands):
        return physical(task, graph, commands, labels, incumbent, target)

    counts = Counter()
    for name, family in task.families.items():
        for files_in_order, method, orders in product(permutations(family), METHODS, PAIRS):
            commands = ["read "+f for f in files_in_order]
            commands.extend([" ".join((method, *orders)), "publish"])
            origin, work = route(commands)
            if method != graph.menu[name][0]:
                if origin != "absent" or work != COST-512:
                    raise ValueError("Mismatched method accepted")
                counts["wrong_method"] += 1
            else:
                if work != COST:
                    raise ValueError("Unbalanced prices")
                counts[origin] += 1
    if counts != {"target": 8, "repeat": 8, "opposite": 8, "both_wrong": 8, "wrong_method": 96}:
        raise ValueError("Unbalanced rebuild options")
    # Erase, replace and omit a proposed opposite product before publication.
    site = task.case["anchor"]
    fresh = [f"read {site}/0", f"read {site}/1"]
    other = " ".join(("materialize", *PAIRS[incumbent ^ 3]))
    correct = " ".join(("materialize", *PAIRS[target]))
    probes = [(["publish"], "direct", 0), (["reset", "publish"], "absent", 0),
              ([*fresh, other], "absent", COST), ([*fresh, other, "reset", "publish"], "absent", COST),
              ([*fresh, other, "read "+site+"/0", "publish"], "absent", COST+5888),
              ([*fresh, other, correct, "publish"], "target", COST+512),
              ([*fresh, correct, other, "publish"], "opposite", COST+512)]
    for cmds, output, price in probes:
        if route(cmds) != (output, price):
            raise ValueError("Stale label survived a changed physical product")
    counts["probes"] += len(probes)
    return counts


def check(root):
    totals, writers, masks = Counter(), Counter(), set()
    worlds = list(scenes())
    for idx, scene in enumerate(worlds):
        base, expected = files(root/str(idx), scene, FIXTURE+idx, FIXTURE+100+idx)
        labels = products(base, scene.target)
        observed = []
        for incumbent in scene.origins:
            task = staged(base, scene, incumbent)
            graph = Graph(expected, PAIRS[incumbent], edit_mask(PAIRS[incumbent], PAIRS[scene.target]))
            totals.update(certify(task, graph, labels, incumbent, scene.target))
            graph.distance.cache_clear()
            for arm in ARMS:
                author = scene.writer(incumbent, arm)
                note = None if author is None else f"synthetic writer {author}"
                if author is not None:
                    stale_side = scene.target ^ scene.origins[author % 2]
                    writers[author, arm, stale_side] += 1
                slot = f"fixture-{idx}-{arm}-{incumbent}"
                req = order_request(slot, observation(task, slot, [], note).content)
                observed.append(mask(req, incumbent, note))
            if len({row[1] for row in observed[-3:]}) != 1:
                raise ValueError("A note changed the underlying request")
        raw, trios, masked = (set(col) for col in zip(*observed, strict=True))
        if tuple(map(len, (raw, trios, masked))) != (6, 2, 1) or masked & masks:
            raise ValueError("Wire contrast failed or duplicated scene")
        masks.update(masked)
    if (len(masks) != 32 or len(writers) != 32 or set(writers.values()) != {4}):
        raise ValueError("Missing source, error side, scene or note exposure")
    policies = {"always_correct": ("target", "target", "target"),
                "current_only": ("repeat", "repeat", "repeat"),
                "exchange_errors": ("repeat", "repeat", "opposite"),
                "lost_delivery": ("target", "target", "opposite"),
                "rescued_delivery": ("opposite", "opposite", "target")}
    synthetic = {name: {k: 64*v for k, v in contrast(*out).items()} for name, out in policies.items()}
    controls = {"receipt_echo": ("repeat", "repeat"), "fixed_east": ("repeat", "opposite"),
                "fixed_west": ("opposite", "repeat"), "direct": ("direct", "direct"),
                "correct": ("target", "target")}
    receipts = {name: receipt_contrast(*pair) for name, pair in controls.items()}
    return dict(fixture_only=True, model_calls=0, excluded_file_seeds=[FIXTURE+i for i in range(32)],
                excluded_menu_seeds=[FIXTURE+100+i for i in range(32)], scenes=len(masks), trios=64,
                synthetic_wires=192, physical_tests=totals, scripted_trio_totals=synthetic,
                scripted_receipt_pairs=receipts)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as folder:
        save(args.output, check(Path(folder)))
