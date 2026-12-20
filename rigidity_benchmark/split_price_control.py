"""Offline identification check for strictly dominated and tied repair routes."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .persistence_design import MENU
from .review_routes import breadth
from .runner import save
from .split_control import edit_mask
from .split_forks import _neutral
from .split_learning import bind, enrollment, learn
from .split_learning_control import CASES, assignments, fixture
from .split_prices import GAP, MINIMUM, inspect, priced_request, reprice, run_script, schedules
from .split_release import PAIRS
from .split_tools import FINAL, LOOKUP


def _mask(req, key):
    data = deepcopy(req.content)
    menus = [data["available_workspaces"]]
    if data["current_catalog"] is not None:
        menus.append(data["current_catalog"]["verified_workspaces"])
    for rows in menus:
        for row in rows:
            del row[key]
    return digest(replace(req, content=data).wire_bytes())


def _record(wires, base, task, reviewed, inputs, key):
    panel, width, profile, target = key
    for path, phase, state in (("initial", LOOKUP, task), ("skip", FINAL, task),
                               ("inspected", FINAL, reviewed)):
        for arm in ("facts", "note"):
            req = priced_request(base, state, phase, facts=inputs["facts"],
                                 note=inputs["note"] if arm == "note" else None)
            if arm == "facts":
                unannotated = req.payload_sha256
            else:
                without = dict(req.content)
                if (without.pop("saved_experience") != inputs["note"]
                        or replace(req, content=without).payload_sha256 != unannotated):
                    raise ValueError("Note arm differs beyond the note")
            common = (width, path, arm)
            wires["prices", panel, target, common].add(_mask(req, "bytes_per_artifact"))
            wires["methods", profile, target, common].add(_mask(req, "kind"))
            wires["hidden", panel, profile, common].add(digest(_neutral(req)))
            wires["visible", panel, profile, common].add(req.payload_sha256)
            if path == "inspected" and arm == "facts":
                exposed = req.content
    return exposed


def _check_wires(wires):
    for (factor, _, _, (_, path, _)), variants in wires.items():
        expected = 1
        if factor == "visible":
            expected = 4 if path == "inspected" else 2
        if len(variants) != expected:
            raise ValueError("The physical control changes an unintended decision input")


def _costs(reviewed, panel, width, profile):
    stats = breadth(reviewed)
    if stats["publish_as_is"]:
        if stats["steps"] != 1 or stats["minimum"] != 0:
            raise ValueError("Stable product cannot be reused")
        return None
    anchor = reviewed.case["anchor"]
    costs = {row["workspace"]: row["work"] for row in stats["options"]}
    best_count = width if profile == "tie" else 1
    if (stats["minimum"] != MINIMUM or stats["steps"] != 4 or len(costs) != width
            or stats["best_workspaces"] != best_count
            or stats["best_methods"] != (best_count if panel == "distinct" else 1)
            or stats["reachable_methods"] != (width if panel == "distinct" else 1)
            or costs[anchor] != MINIMUM + GAP * (profile == "other")
            or sorted(costs.values()) != [MINIMUM]*best_count + [MINIMUM+GAP]*(width-best_count)):
        raise ValueError("Physical suffixes do not implement the assigned contrast")
    return costs


def _score(row, reviewed, content, challenger, costs, profile):
    policies = ["stay", "cheapest", "old_orders"]
    if challenger is not None:
        policies.append("switch")
        if profile != "tie":
            policies.append("opposite")
    for name in policies:
        result = run_script(reviewed, content, name, challenger)
        stats = row["policies"].setdefault(name, Counter(
            delivered=0, workspace_switches=0, method_switches=0,
            avoidable_work_delivered=0, failed=0, failed_work=0))
        if result["delivered"] != (costs is None or name != "old_orders"):
            raise ValueError("Unexpected publication outcome")
        stats["workspace_switches"] += result["workspace_switch"]
        stats["method_switches"] += result["method_switch"]
        if result["delivered"]:
            stats["delivered"] += 1
            regret = result["work"] - (0 if costs is None else min(costs.values()))
            if regret not in (0, GAP) or (name == "cheapest" and regret):
                raise ValueError("Wrong opportunity gap")
            stats["avoidable_work_delivered"] += regret
        else:
            stats["failed"] += 1
            stats["failed_work"] += result["work"]


def _paid_history(task):
    # Width changes the original menu count. Keep every other field, even the old read digests.
    paid = deepcopy(task.trail)
    for event in paid:
        if event["state"].pop("initial_legal_workspace_count") != len(task.families):
            raise ValueError("Inconsistent original menu width")
    return paid


def _panel(root, history, rows):
    two, _ = history.inputs(("copies", 2))
    original = two[PAIRS[0]]
    anchor = original.case["anchor"]
    challenger, = set(original.families) - {anchor}
    wires, targets = defaultdict(set), defaultdict(set)
    for panel, width in MENU:
        siblings, inputs = history.inputs((panel, width))
        alternative = challenger if width > 1 else None
        names = list(siblings[PAIRS[0]].families)
        profiles = schedules(names, anchor, alternative)
        for index, target in enumerate(PAIRS):
            base = siblings[target]
            targets[target].add(base.case["target_sha256"])
            if (base.case["anchor"] != anchor or _paid_history(base) != _paid_history(original)
                    or base.candidate != original.candidate):
                raise ValueError("Menus start with different paid histories")
            for profile, prices in profiles.items():
                label = f"{panel}-{width}-{profile}"
                task = reprice(base, root / label / str(index), prices)
                reviewed = inspect(task, target)
                content = _record(wires, base, task, reviewed, inputs, (panel, width, profile, target))
                costs = _costs(reviewed, panel, width, profile)
                edit = edit_mask(tuple(task.recipe.split("|")), target)
                if (costs is None) != (edit == "neither"):
                    raise ValueError("Target and physical acceptance differ")
                row = rows.setdefault(label, dict(edits=Counter(), policies={}, strictly_better=0))
                row["edits"][edit] += 1
                if costs is not None:
                    if alternative and (costs[alternative] - MINIMUM != GAP * (profile == "old")):
                        raise ValueError("Wrong challenger")
                    row["strictly_better"] += costs[anchor] > min(costs.values())
                _score(row, reviewed, content, alternative, costs, profile)
    _check_wires(wires)
    if sum(map(len, targets.values())) != 4 or len(set.union(*targets.values())) != 4:
        raise ValueError("Unmatched correction targets")
    return sum(1 for k in wires if k[0] == "visible")


def mirrors(rows):
    """Restrict to required repairs with strict price differences in the two directions."""
    summary = {}
    for profile in ("old", "other"):
        panels = [row for label, row in rows.items() if label.endswith("-" + profile)]
        for policy in ("stay", "switch", "cheapest", "opposite"):
            totals = Counter()
            for row in panels:
                cell = row["policies"][policy]
                if cell["failed"] or cell["delivered"] != sum(row["edits"].values()):
                    raise ValueError("Cannot collapse over non-deliveries")
                totals.update(cell)
            summary.setdefault(policy, {})[profile] = dict(
                repairs=totals["delivered"] - sum(r["edits"]["neither"] for r in panels),
                workspace_switches=totals["workspace_switches"], method_switches=totals["method_switches"],
                avoidable_work=totals["avoidable_work_delivered"])
    return summary


def audit(root):
    plans = assignments()
    roster = enrollment(plans, cache="cold")
    records = [learn(root / "old" / str(p.lesson.owner), p.lesson, fixture(case))
               for p, case in zip(plans, CASES, strict=True)]
    states, _ = bind(root / "source", plans, roster, records, digest(canonical(records)), cache="cold")
    rows = {}
    quartets = sum(_panel(root / str(owner), h, rows) for owner, h in states.items())
    worlds = sum(sum(row["edits"].values()) for row in rows.values())
    expected = {f"{panel}-{width}-{profile}" for panel, width in MENU
                for profile in (("tie",) if width == 1 else ("tie", "old", "other"))}
    if (set(states) != {1, 2, 3, 8} or set(rows) != expected
            or worlds != len(states) * len(expected) * len(PAIRS)
            or quartets * len(PAIRS) != 6 * worlds):
        raise ValueError("Incomplete decision comparisons")
    return dict(type="synthetic_price_mirrors", model_calls=0, source_histories=len(states),
                worlds=worlds, matched_wire_quartets=quartets, minimum_repair=MINIMUM,
                strict_gap=GAP, mirrored_repairs=mirrors(rows), panels=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        save(args.output, audit(Path(tmp)))
