"""Rebuild submitted products from public command prefixes in the three common-record studies."""

from dataclasses import dataclass
from itertools import permutations

from rigidity_benchmark.diversity_state import sites
from .acquisition_roles import read, require
from .cue_inputs import learning, shown, verify_inputs
from .opposed_sources import BANKS, catalog, panels, release
from .side_execution import Execution, FEE, execute

VIEWS = ("fixed_history", "matched", "east", "west")
SIDES = {"fixed_history": None, "matched": 0, "east": 2, "west": 1}


@dataclass(frozen=True)
class Decision:
    block: int
    scene: int
    writer: int | None
    arm: str
    mode: str
    order: int
    width: int
    action: Execution


def check_triplets(plan):
    draws = plan["draws"]["triplets"]
    orders = list(permutations(BANKS))
    seq = [item for g in plan["schedule"] for item in g["sequence"]]
    require(len(seq) == 192 and len(draws) == 64, "Missing exposures")
    for i, item in enumerate(seq):
        t, pos = divmod(i, 3)
        require(draws[t] in range(6) and (item["triplet"], item["position"], item["mode"]) ==
                (t, pos, orders[draws[t]][pos]), "Triplet ordering disagrees with draw")


def load(version, history):
    verify_inputs(version)
    root = release(version)
    _, schedule, rows = catalog(version)
    panels(version, schedule, rows)
    plan = read(root / "plan.json")
    if version == 35:
        check_triplets(plan)
    commands = read(root / "actions.json")["decisions"]
    raw = {r["slot"]: r for r in commands}
    paths = read(root / "analysis/paths.json")
    require(len(raw) == len(commands) and raw.keys() == paths.keys() == schedule.keys(),
            "Action or path mismatch")
    groups = plan["schedule"]
    banks = {g["owner"]: [history[h, e] for h in g["sources"] for e in (1, 2)] for g in groups}
    visible, cells = {}, {}
    for group in groups:
        owners = dict(zip(group["contracts"], group["sources"], strict=True))
        for order, item in enumerate(group["sequence"]):
            slot, scene, arm = (item[k] for k in ("slot", "scene", "arm"))
            mode = item.get("mode", "default")
            target, w = item["target"], item["width"]
            require(item["reference"] == target ^ 2 and item["goal"] == "east" and
                    owners.get(item["source_order"]) == item["note_owner"], "Source mismatch")
            menu = sites(group["menu_seed"], w, item["rotation"])
            # This compares task-side operands. Original wire identity is a separate private check.
            cue = shown(version, groups, group, item, banks)
            signature = (group["owner"], target, w, tuple(menu.items()), cue, item.get("first_example"))
            key = (scene, mode)
            require(visible.setdefault(key, signature) == signature, "Different shared cue")
            path, request, row = paths[slot], raw[slot], rows[slot]
            require(path["terminal"] == request["terminal"] == row["terminal"] and
                    (request["terminal"] == "execute") == (request["commands"] is not None),
                    "Terminal status mismatch")
            action = execute(request["commands"] or [], menu, target, path)
            published = row["published_orders"]
            require(action.result == (int(published) ^ target if published else None)
                    and int(row["catalog"]) == FEE and action.work + FEE == int(row["total"])
                    and action.steps == int(row["executed"]), "Reported product or work mismatch")
            unit = cells.setdefault(key, {})
            require(arm not in unit, "Duplicate arm")
            unit[arm] = Decision(group["owner"], scene, item["note_owner"], arm, mode, order, w, action)
    require(len(cells) == (48 if version == 35 else 32)
            and all(set(c) == set(VIEWS) for c in cells.values()), "Incomplete scene")
    return cells


def studies():
    history = learning()
    return {n: load(n, history) for n in (34, 35, 36)}
