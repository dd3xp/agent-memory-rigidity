"""Rebuild v26-v33 exchange units before consulting published scores.

Replay the frozen action lists on the public state graph. Read the physical
edit relative to the original order. Pair by assignment window and period.
"""
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from runpy import run_path

from .order_fields import graph_of, RELEASES
from .runner import load

ROOT = Path("research/benchmark-results")
CONTROLS = ROOT / "identification-controls"
KIT = CONTROLS / "unit-counts"
PORTABLE = run_path(str(KIT / "verify.py"))
BITS = {"neither": 0, "east": 2, "west": 1, "both": 3}
CATEGORIES = ("fresh_ok", "fresh_rejected", "direct", "empty", "not_published", "unparsed")


def require(condition, why):
    if not condition:
        raise ValueError(why)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def registered_plan(folder, v):
    protocol = load(ROOT.parent / "protocols" / f"{RELEASES[v-26]}-v{v}.json")
    path = folder / "plan.json"
    plan = load(path)
    require(plan["study"] == protocol["study"] == folder.name
            and fingerprint(path) == protocol["plan_sha256"], "Plan mismatch")
    if v == 33:
        parent = ROOT / "release-v32-competing-visibility"
        source = load(parent / "plan.json")
        canonical = json.dumps(source, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        require(plan["source_study"] == protocol["source_study"] == parent.name
                and sha256(canonical.encode()).hexdigest() == plan["source_plan_sha256"]
                == protocol["source_plan_sha256"], "Wrong shared learning source")
        require(load(folder/"actions.json")["enrolled"] == load(parent/"actions.json")["enrolled"]
                and not plan["acquisition"], "New acquisition in v33")
        verify_overlap(source, plan)
    return plan


def verify_overlap(source, reused):
    """Count the unchanged author/role, files and goal slots, without exporting their identities."""
    def keys(plan):
        fields = ("scene", "side", "arm", "writer", "width", "menu_seed",
                  "incumbent", "target", "rotation", "heldout", "anchor_rank")
        return Counter(tuple(row[k] for k in fields)
                       for group in plan["schedule"] for row in group["sequence"]
                       if not row["visible"] and row["arm"] in ("current", "stale"))

    before, after = keys(source), keys(reused)
    require(len(before) == 64 and set(before.values()) == {1} and after == before + before,
            "Unpaired v32-v33 settings")


def replay(v, plan, group, row, action, archived):
    require(action["slot"] == row["slot"], "Wrong action slot")
    terminal, commands = action["terminal"], action["commands"]
    require(terminal in ("execute", "invalid", "refusal", "output_limit")
            and (terminal == "execute") == (commands is not None), "Unresolved input")
    graph, _ = graph_of(v, plan, group, row)
    try:
        out = graph.evaluate(terminal, commands)
    finally:
        graph.distance.cache_clear()
    require(out == archived, "Replay disagrees with public path")
    path = out["path"]
    if terminal != "execute":
        return "unparsed", None
    if not path or path[-1]["action"] != "publish":
        return "not_published", None
    require(len(path) == len(commands) and commands[-1] == "publish", "Trailing command")
    if len(path) > 1 and path[-2]["status"] == "materialized":
        edit = path[-2]["edit"]
        require(edit in BITS and (v == 29 or (out["goal"] == edit) == out["delivered"]),
                "Inconsistent submitted edit")
        return ("fresh_ok" if out["delivered"] else "fresh_rejected"), edit
    if v >= 29 and len(path) == 1:
        return "direct", None
    require(not out["delivered"], "Empty publication accepted")
    return "empty", None


def role(v, r):
    a = r["arm"]
    if v == 26:
        return a if r["goal"] != "neither" else None
    if v == 27:
        return a if a in ("stale", "matched") else None
    if v == 28:
        return a if a in ("east", "west") else None
    if v == 29:
        return (a, r["kind"]) if r["kind"] in ("critical", "tolerated") else None
    if v == 30:
        return a if a in ("aligned", "contrary") else None
    if v == 31:
        return r["visible"] if a == "off" else None
    if v == 32:
        return (a, r["visible"]) if a in ("off", "stale") else None
    if v == 33:
        return r["augmented"] if a == "stale" else None
    raise ValueError("Unknown version")


def unit_key(v, group, row):
    # v26 numbers windows anew for each goal. v30+ has two periods per window.
    part = row["goal"] if v == 26 else row.get("period")
    return group["owner"], row["window"], part


def event(v, edit, out):
    if v == 29:
        return out["work"] if out["delivered"] else None
    if v == 28:
        if edit is None:
            return 0
        mismatch = BITS[edit] ^ BITS[out["goal"]]
        return int(mismatch == 2) - int(mismatch == 1)
    return int(edit == ("neither" if v in (26, 27, 31) else "both"))


def components(v, values):
    """Two signed terms that must be flipped together. No row filtering."""
    expected = 4 if v in (29, 32) else 2
    require(len(values) == expected, "Incomplete exchange unit")
    if v == 29:
        def joint(arm):
            return int(values[arm, "tolerated"] == 0 and values[arm, "critical"] == 12288)
        return joint("facts"), -joint("note")
    if v == 32:
        hidden = values["stale", False] - values["off", False]
        visible = values["stale", True] - values["off", True]
        return hidden, -visible
    first, second = {26: ("note", "facts"), 27: ("stale", "matched"),
                     28: ("east", "west"), 30: ("contrary", "aligned"),
                     31: (True, False), 33: (True, False)}[v]
    return values[first], -values[second]

def insert(roles, label, value):
    require(label not in roles, "Repeated primary role")
    roles[label] = value


def coverage(inventory):
    return {k: inventory[k] for k in CATEGORIES}


def check_observed(v, folder, row, width_totals, grid):
    """Do not use reference scores until the observed table is complete."""
    recorded = load(folder / "analysis/scores.json")["registered"]
    r = row["result"]
    net_key = {31: "repeat_net", 33: "excess_j"}.get(v, "net")
    unit_key = {31: "pairs", 32: "units"}.get(v, "n")
    require(recorded[net_key] == r["net"] and recorded[unit_key] == row["eligible"]
            and isclose(recorded["two_sided_p"], float(Fraction(r["two_sided_p"])), rel_tol=1e-12),
            "Published estimate mismatch")
    fields = load(CONTROLS/"order-fields/evidence.json")["studies"][str(v)]
    labels = load(CONTROLS/"order-labels/bounds.json")["studies"][str(v)]
    stage = load(CONTROLS/"order-stages/stages.json")["studies"][str(v)]
    for reference in (fields, labels, stage["registered"]):
        require(reference["units"] == row["eligible"] and
                all(r[k] == reference[k] for k in ("net", "two_sided_p", "denominator")),
                "Prior graph checks disagree")
    require(width_totals == fields["net_by_width"], "Width discrepancy")
    # This is the fully observed code only. No completion under a reduced code is an input.
    full = labels["codes"]["0123"]["at_released_net"]
    require(full["low"]["histogram"] == full["high"]["histogram"] == r["signed"],
            "Full order histogram discrepancy")
    inventory, previous = row["all_outcomes"], stage["all_decisions"]
    pub = previous["publish"]
    require(inventory["fresh_ok"] == previous["fresh_accepted"] and
            inventory["fresh_rejected"] == previous["fresh_rejected"] and
            inventory["direct"] == pub.get("direct", 0) and inventory["empty"] == pub.get("empty", 0)
            and inventory["unparsed"] + inventory["not_published"] == pub.get("not_reached", 0),
            "Publication inventory changed")
    if v in (28, 32):
        freq = recorded["counts" if v == 28 else "histogram"]
        require(r["signed"] == [freq[str(d)] for d in PORTABLE["BINS"]], "Published signs disagree")
    if v == 28:
        crosscheck_28(row, grid)


def crosscheck_28(row, grid):
    kit = load(CONTROLS/"evidence-units/block-counts.json")
    block, = [x for x in kit["studies"] if x["study"] == "competing"]
    with (CONTROLS/"opposed-workflows/endpoints.csv").open(encoding="utf-8", newline="") as fh:
        endpoint, = [x for x in csv.DictReader(fh) if x["version"] == "28"]
    published = row["result"]
    same_source = sum(grid[2]) + sum(r[2] for r in grid)
    rival = sum(grid[0]) + sum(r[0] for r in grid)
    require((same_source, rival) == (block["first"], block["second"])
            and block["sources"] == row["histories"]["used"] and block["evaluated"] == row["decisions"]
            and block["delta_counts"] == published["signed"] and block["tail"] == published["two_sided_p"]
            and block["opportunities"] == published["denominator"], "v28 author counts changed")
    require(endpoint["assignment_unit"] == "scene" and int(endpoint["included_units"]) == row["eligible"]
            and int(endpoint["positions"]) == row["primary"] == published["denominator"]
            and int(endpoint["raw_net"]) == published["net"]
            and endpoint["two_sided"] == published["two_sided_p"]
            and endpoint["protocol_sha256"] == fingerprint(ROOT.parent/"protocols/competing-v28.json"),
            "v28 author endpoint changed")


def derive(v, folder):
    plan = registered_plan(folder, v)
    actions = load(folder/"actions.json")
    paths = load(folder/"analysis/paths.json")
    require(actions["study"] == plan["study"], "Wrong release")
    enrolled = actions["enrolled"]
    authors = {r["owner"] for r in enrolled}
    qualified = {r["owner"] for r in enrolled if r["staged"]}
    require(len(authors) == len(enrolled) and all(
        r["staged"] == (r["deliveries"] > 0 and r["note"]) for r in enrolled
    ), "Learning eligibility mismatch")

    planned, listed, used, seen = set(), set(), set(), set()
    units, widths = defaultdict(dict), {}
    outcomes, included = Counter(), Counter()
    iterator = iter(actions["decisions"])
    for group in plan["schedule"]:
        sources = set(group.get("sources", [group["owner"]]))
        require(sources <= authors and not sources & listed, "Learning panels overlap")
        listed.update(sources)
        eligible = sources <= qualified
        if eligible:
            used.update(sources)
        for r in group["sequence"]:
            label = role(v, r)
            key = unit_key(v, group, r)
            if label is not None:
                planned.add(key)
            if not eligible:
                continue
            slot = r["slot"]
            require(slot not in seen and slot in paths, "Duplicate or missing eligible slot")
            seen.add(slot)
            act = next(iterator, None)
            require(act is not None, "Missing action")
            outcome = paths[slot]
            status, edit = replay(v, plan, group, r, act, outcome)
            outcomes[status] += 1
            if label is not None:
                included[status] += 1
                require(widths.setdefault(key, r["width"]) == r["width"], "Mixed widths")
                insert(units[key], label, event(v, edit, outcome))
    require(listed == authors and next(iterator, None) is None and seen == set(paths), "Bad roster")
    require(Counter(widths.values()) == {w: len(units)//4 for w in range(1, 5)}, "Unbalanced units")
    grid = [[0]*3 for _ in range(3)]
    by_width = {str(w): 0 for w in range(1, 5)}
    for key, unit in units.items():
        a, b = components(v, unit)
        grid[1+a][1+b] += 1
        by_width[str(widths[key])] += a + b
    result = PORTABLE["measure"](v, grid)
    row = dict(planned=len(planned), eligible=len(units), decisions=len(seen),
               primary=sum(included.values()), outside_primary=len(seen)-sum(included.values()),
               histories=dict(listed=len(authors), qualified=len(qualified), used=len(used),
                              reused_from_32=len(used) if v == 33 else 0),
               all_outcomes=coverage(outcomes), primary_outcomes=coverage(included),
               components=grid, result=result)
    check_observed(v, folder, row, by_width, grid)
    return row


def synthesize():
    studies = {str(v): derive(v, ROOT / f"release-v{v}-{suffix}")
               for v, suffix in enumerate(RELEASES, 26)}
    report = dict(post_hoc=True, model_calls=0, bins=list(PORTABLE["BINS"]),
                  component_bins=[-1, 0, 1], studies=studies)
    PORTABLE["verify"](report)
    return report


if __name__ == "__main__":
    PORTABLE["check_file"](KIT / "counts.json")
    require(synthesize() == load(KIT / "counts.json"), "Aggregate export differs")
    print("verified eight unit tables from public actions")
