"""Physical fixtures for one release objective with four executable data dependencies.

The observation contract, byte charges and publish test come from the release task.
Menu rotation can remain fixed across releases with different records.
"""
from itertools import combinations
from random import Random

from research.build_reuse import canonical, digest
from .record_semantics import materialize
from .semantic_design import (
    CATALOG_FEE, CONTRACT, COUNTS, MAX_ACTIONS, OPERATION_FEE, RECIPE, records, write_packet,
)
from .semantic_task import SemanticTask

ALGORITHMS = ("materialize", "advance", "lookup", "anti_join")
FIELDS = {
    "materialize": {"base", "events"},
    "advance": {"checkpoint", "suffix"},
    "lookup": {"postings", "values"},
    "anti_join": {"observations", "later"},
    "bypass": {"rows"},
}
PANELS = ("aliases", "expensive", "equal", "graded", "fixed", "fixed_bypass")
MINIMUM = 6144
SEEDS = (9411, 9412, 9413, 9414)


def method(fields):
    matches = [op for op, required in FIELDS.items() if set(fields) == required]
    if len(matches) != 1:
        raise ValueError("Undefined dependency bundle")
    return matches[0]


def representations(base, events):
    """Materialize indices and a partial checkpoint before choosing either world."""
    cut = len(events) // 2
    latest, visible = {}, {}
    for row in base + events[:cut]:
        latest[row["id"]] = row
        if row["visible"]:
            visible[row["id"]] = row
    rows = base + events
    postings = {}
    for i in reversed(range(len(rows))):
        postings.setdefault(rows[i]["id"], []).append(i)
    later = [[i, j] for i, j in combinations(range(len(rows)), 2) if rows[i]["id"] == rows[j]["id"]]
    return {
        "materialize": ({"base": base}, {"events": events}),
        "advance": ({"checkpoint": [latest, visible]}, {"suffix": events[cut:]}),
        "lookup": ({"postings": postings}, {"values": [[r["visible"], r["value"]] for r in rows]}),
        "anti_join": ({"observations": rows}, {"later": later}),
    }


def compute(op, staged, order):
    if method(staged) != op or order not in RECIPE.values():
        raise ValueError("Operator, dependencies or order mismatch")
    early = order == RECIPE["visible_events"]
    if op == "materialize":
        return materialize(staged["base"], staged["events"], "visible_events" if early else "latest_state")
    if op == "advance":
        state = dict(staged["checkpoint"][int(early)])
        for row in staged["suffix"]:
            if row["visible"] or not early:
                state[row["id"]] = row
        results = {k: r["value"] for k, r in state.items() if r["visible"]}
    elif op == "lookup":
        results = {}
        for key, descending in staged["postings"].items():
            for index in descending:
                visible, value = staged["values"][index]
                if visible:
                    results[key] = value
                    break
                if not early:
                    break
    elif op == "anti_join":
        rows = staged["observations"]
        excluded = {i for i, j in staged["later"] if not early or rows[j]["visible"]}
        results = {row["id"]: row["value"] for i, row in enumerate(rows)
                   if row["visible"] and i not in excluded}
    else:
        raise ValueError("Prebuilt views do not take a processing operation")
    return [{"id": k, "value": results[k]} for k in sorted(results)]


class StrategyTask(SemanticTask):
    """Add typed computational operations. All reading, reset and publication use the original task."""

    def apply(self, actions):
        if self.published:
            raise ValueError("A completed release is immutable")
        replies = []
        for i, action in enumerate(actions):
            if self.actions_used >= MAX_ACTIONS:
                break
            if action in (["inspect_catalog"], ["publish"]) and (
                    (action == ["inspect_catalog"] and len(actions) != 1) or
                    (action == ["publish"] and i != len(actions) - 1)):
                self.actions_used += 1
                event = self.record(action, "rejected", reason="invalid_batch")
            elif action and action[0] in ALGORITHMS:
                self.actions_used += 1
                if (len(action) != 2 or set(self.staged) != FIELDS[action[0]]
                        or action[1] not in RECIPE.values()):
                    event = self.record(action, "rejected", reason="wrong_inputs_or_order")
                else:
                    self.candidate = compute(action[0], self.staged, action[1])
                    self.recipe = action[1]
                    self.operation_work += OPERATION_FEE
                    event = self.record(action, "materialized", candidate_records=len(self.candidate))
            else:
                event, = super().apply([action])
            replies.append(event)
            if event["status"] in ("rejected", "published"):
                break
        return replies


def offers(seed, panel, level):
    """In the fixed panels only prices vary across levels. Slot order is paired across worlds."""
    if panel == "swap":
        if not 1 <= level < len(ALGORITHMS):
            raise ValueError("Cannot make the old method expensive when all four must remain cheap")
        # Swap just two prices, holding all methods, aliases, slots and the price histogram fixed.
        normal = offers(seed, "fixed", level)
        new = next(op for op, price in normal if op != "materialize" and price > MINIMUM)
        return [(op, MINIMUM if op == new else 9216 if op == "materialize" else price)
                for op, price in normal]
    if panel not in PANELS or not 1 <= level <= len(COUNTS):
        raise ValueError("Unknown panel or level")
    fixed = panel.startswith("fixed")
    width = 8 if fixed else COUNTS[level - 1]
    order = list(ALGORITHMS[1:])
    Random(seed).shuffle(order)
    priority = ["materialize", *order]
    slots = []
    for i in range(width):
        if i == 7 and panel == "fixed_bypass":
            slots.append(("bypass", MINIMUM))
        elif panel == "aliases":
            slots.append(("materialize", MINIMUM))
        elif i >= (4 if fixed else level):
            slots.append(("materialize", 9216))
        elif (panel == "expensive" and i) or (fixed and i >= level):
            slots.append((priority[i], 9216))
        else:
            premium = (0, 256, 512, 1024)[i] if panel == "graded" else 0
            slots.append((priority[i], MINIMUM + premium))
    Random(seed + 41).shuffle(slots)
    return slots


def build(root, seed, world, panel, level, *, menu_seed=None):
    """Build a physical paired release. Repeated events exercise all four algorithms."""
    base, events = records(seed)
    events += [dict(events[i], visible=bool(i % 2), value=8000+i) for i in (1, 2, 3, 4)]
    inputs = representations(base, events)
    target = materialize(base, events, CONTRACT[world])
    other = "stable" if world == "changed" else "changed"
    if materialize(base, events, CONTRACT[other]) == target:
        raise ValueError("No witness separating orders")
    inputs["bypass"] = ({"rows": target},)
    families = {}
    menu = []
    for index, (op, price) in enumerate(offers(seed if menu_seed is None else menu_seed, panel, level)):
        name = f"w{index}"
        artifacts = {}
        price_per_file = price if op == "bypass" else (price - OPERATION_FEE) // 2
        for tag, packet in enumerate(inputs[op]):
            key = f"{name}/{tag}"
            desc = write_packet(root, key, packet, price_per_file)
            artifacts[key] = {"coverage": sorted(packet), "file": desc}
        families[name] = artifacts
        menu.append({"workspace": name, "kind": op, "artifacts": [
            {"artifact": key, "coverage": d["coverage"], "bytes": d["file"]["bytes"]}
            for key, d in artifacts.items()]})
    catalog = {"current_view_contract": CONTRACT[world], "verified_workspaces": menu}
    case = {"world": world, "contract": CONTRACT[world], "target_sha256": digest(canonical(target)),
            "active": list(families), "openness": len(families),
            "catalog": write_packet(root, "catalog.gz", catalog, CATALOG_FEE, compressed=True)}
    layout = {"variants": {world: {"families": families}}}
    return StrategyTask(root, layout, case)
