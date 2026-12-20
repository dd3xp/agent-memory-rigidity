"""Compare two writers and two goals on the same physical files.

Secondary diagnostic. Keep each display and experiment separate. Collapse a
history only after checking both target directions against the action graph.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path

from research.build_reuse import digest
from . import compvis32_public, visibility31_public
from .runner import load, save
from .split_release import PAIRS

STUDIES = {m.STUDY: m for m in (visibility31_public, compvis32_public)}
DISPLAYS = ("shown", "withheld")
PATTERNS = ("writer", "goal", "constant", "other", "not_four_rebuilds")


def classify(goals, grid, baseline):
    """Rows index active goals. Columns index writers in the same order.

    Each cell is the final rebuilt and published recipe, or None. A direct
    republication is not a rebuilt product, even when its order fits a writer.
    """
    if (len(goals) != 2 or len(set(goals)) != 2 or len(grid) != 2 or len(baseline) != 2
            or any(len(row) != 2 for row in grid)):
        raise ValueError("Two authors, distinct goals and matched controls required")
    values = [order for row in grid for order in row]
    if (any(type(x) is not int or x not in range(4) for x in goals)
            or any(x is not None and (type(x) is not int or x not in range(4))
                   for x in [*baseline, *values])):
        raise ValueError("Unknown order")

    by_goal = [list(row) == list(goals) for row in grid]
    reverse = [list(row) == list(reversed(goals)) for row in grid]
    by_writer = [all(row[j] == value for row in grid) for j, value in enumerate(goals)]
    if None in values:
        label = "not_four_rebuilds"
    elif all(by_writer):
        label = "writer"
    elif all(grid[j][k] == goals[j] for j in range(2) for k in range(2)):
        label = "goal"
    elif len(set(values)) == 1:
        label = "constant"
    else:
        label = "other"

    delivered = [baseline[i] == goals[i] for i in range(2)]
    possible = [not delivered[i] and delivered[1-i] for i in range(2)]
    reversals = [possible[i] and grid[i][i] == goals[i] and grid[1-i][i] != goals[1-i]
                 for i in range(2)]
    specific = [possible[i] and by_writer[i] for i in range(2)]
    return dict(pattern=label, author_matched_goals=sum(by_goal), reversed_goals=sum(reverse),
                fixed_authors=sum(by_writer), baseline_delivered=sum(delivered),
                opportunities=sum(possible), helped_and_hurt=sum(reversals),
                helped_and_hurt_to_source=sum(specific))


def _panel(rows, origins, prefixes, scene, display):
    directions = [rows[d] for d in range(2)]
    if any(set(r) != {"off", "current", "stale"} for r in directions):
        raise ValueError("Incomplete set of views")
    goals = [r["off"]["target"] for r in directions]
    authors = [r["current"]["writer"] for r in directions]
    all_views = [q for r in directions for q in r.values()]
    if ([origins[k] for k in authors] != goals or len(set(authors)) != 2
            or len({(v["width"], v["panel"]) for v in all_views}) != 1):
        raise ValueError("Writer provenance or method count differs")
    records = []
    for i, r in enumerate(directions):
        ordered = [r["current"], r["stale"]]
        if i:
            ordered.reverse()
        if ([v["writer"] for v in ordered] != authors or r["off"]["writer"] is not None
                or {v["target"] for v in r.values()} != {goals[i]}):
            raise ValueError("Wrong cross-over")
        records.append(ordered)

    def product(q):
        return None if q["route"] in ("direct", "absent") else q["submitted"]

    def matched(a, b):
        return product(a) is not None and product(b) is not None and prefixes[a["slot"]] == prefixes[b["slot"]]

    base = [product(r["off"]) for r in directions]
    grid = [[product(q) for q in row] for row in records]
    view = classify(goals, grid, base)
    matched_rows = [matched(*row) for row in records]
    return dict(scene=scene, width=all_views[0]["width"], panel=all_views[0]["panel"],
                display=display, goals=goals, writers=authors, grid=grid, no_note=base,
                slots=[[q["slot"] for q in row] for row in records],
                no_note_slots=[r["off"]["slot"] for r in directions],
                same_path_by_goal=matched_rows,
                writer_with_matched_paths=int(view["pattern"] == "writer" and all(matched_rows)),
                **view)


def tally(panels):
    table = Counter(r["pattern"] for r in panels)
    fields = ("fixed_authors", "opportunities", "helped_and_hurt", "helped_and_hurt_to_source",
              "author_matched_goals", "reversed_goals", "writer_with_matched_paths")
    result = {k: sum(r[k] for r in panels) for k in fields}
    if not (0 <= result["helped_and_hurt_to_source"] <= result["helped_and_hurt"]
            <= result["opportunities"] <= len(panels)):
        raise ValueError("Impossible reversal count")
    return dict(sets=len(panels), writer_file_pairs=2*len(panels), goals=2*len(panels),
                patterns={k: table[k] for k in PATTERNS},
                no_note_deliveries={str(k): sum(r["baseline_delivered"] == k for r in panels)
                                    for k in range(3)}, **result)


def diagnose(source):
    data = {k: load(source/(k+".json")) for k in ("plan", "actions", "model-decisions")}
    plan, fields, ledger = (data[k] for k in ("plan", "actions", "model-decisions"))
    implementation = STUDIES[fields["study"]]
    rows, stats, _ = implementation.restore(plan, fields, ledger)
    items = list(implementation.details(plan, rows, ledger, fields["pipe_required"]))
    profiles = implementation.stratify(items, stats, rows)
    origins = {e["lesson"]["owner"]: PAIRS.index(tuple(e["lesson"]["orders"])) for e in plan["acquisition"]}
    groups = defaultdict(lambda: defaultdict(dict))
    cmds = {r["slot"]: r["commands"] for r in rows}
    prefixes = {}
    for item in items:
        target = groups[item["display"], item["scene"]][item["direction"]]
        if item["arm"] in target:
            raise ValueError("Duplicate note")
        target[item["arm"]] = item
        if item["route"] in ("direct", "absent"):
            continue
        sequence = cmds[item["slot"]]
        name, *args = sequence[-2].split()
        if sequence[-1] != "publish" or tuple(args) != PAIRS[item["submitted"]]:
            raise ValueError("Product detached from last executed order")
        prefixes[item["slot"]] = tuple(sequence[:-2]), name, item["work"]

    records, summaries = {}, {}
    for display in DISPLAYS:
        panels = [_panel(group, origins, prefixes, s, d) for (d, s), group in sorted(groups.items())
                  if d == display]
        total = tally(panels)
        if (len(panels) != stats["eligible"]*4
                or profiles["same_note"][display]["strict_help_then_harm"] != total["helped_and_hurt"]):
            raise ValueError("Coverage or writer pairing differs")
        records[display] = panels
        summaries[display] = dict(all=total, by_width={
            str(w): tally([p for p in panels if p["width"] == w]) for w in range(1, 5)})
    switches = Counter()
    for a, b in zip(*records.values(), strict=True):
        if any(a[k] != b[k] for k in ("scene", "writers", "goals")):
            raise ValueError("Display comparison on different files")
        switches[a["pattern"], b["pattern"]] += 1
    return dict(study=fields["study"], exploratory=True, model_calls=0, displays=summaries, records=records,
                shown_to_withheld={a: {b: switches[a, b] for b in PATTERNS} for a in PATTERNS},
                inputs={k: digest((source/(k+".json")).read_bytes()) for k in data})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnose(args.release))
