"""Cross-check aggregate projections. No decision files or external services."""

import csv
import json
from pathlib import Path

from . import evidence_units, exchange_tables, menu_sensitivity, partial_pairs, price_ladders

PAPER = Path(__file__).resolve().parent
ROOT = PAPER.parent / "benchmark-results"
PRICES = ROOT / price_ladders.FOLDER


def require(ok, name):
    if not ok:
        raise ValueError("Inconsistent " + name)


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def read(path):
    return json.loads(path.read_bytes())


def matched_bounds(cell, planned, spread):
    """Specific to fully paired observations and wholly absent pairs."""
    n = int(cell["pairs"])
    missing = planned - n
    require(0 <= n <= planned and spread > 0, "menu size")
    own, blank = int(cell["old"]), int(cell["blank_old"])
    require(0 <= own <= n and blank == 0, "paired directions")
    gap = int(cell["joint_gap"])
    require(gap == spread * own + int(cell["other"]), "old and intermediate charges")
    # The frozen group includes both end prices for each missing case.
    # Endpoints concern the joint charge total if missing pairs also deliver.
    return (planned, n, own - missing, own + missing, gap - missing * spread, gap + missing * spread)


def check_interruption(units, panels, geometry):
    source = read(ROOT / price_ladders.STOPPED / "stopped-groups.json")
    study = units["interrupted"]
    require(study["analysis"] == "stopped" and not study["design_tail"], "stopped inference")
    grid = {x: {y: 0 for y in partial_pairs.LABELS} for x in partial_pairs.LABELS}
    def collapse(label):
        require(label in {"best", "middle", "failure", "old", "unobserved"}, "stopped action")
        return label if label in ("unobserved", "old") else "other"

    for i, line in source["joint_choices"].items():
        for j, count in line.items():
            grid[collapse(i)][collapse(j)] += count
    require(all(grid[x]["unobserved"] == grid["unobserved"][x] == 0 for x in ("old", "other")),
            "one-sided missing decisions")
    limits = partial_pairs.bounds(grid, int(study["planned_scenes"]))
    require(not limits["full_table_observed"] and limits["complete"] == int(study["scenes"]),
            "partial grid")
    planned = geometry["planned"]
    spread = geometry["current_prior"] - geometry["current_best"]
    cells = [c for c in panels if c["panel"] == "v45_up"]
    require(sorted(int(c["width"]) for c in cells) == [2, 3, 4], "missing width")
    by_width = {c["width"]: matched_bounds(c, planned, spread) for c in cells}
    total = tuple(map(sum, zip(*by_width.values())))
    require([min(limits["net_counts"]), max(limits["net_counts"])] == list(total[2:4]),
            "aggregate and per-width bounds")
    actual = {k: v for k, v in by_width.items()}
    actual["all"] = total
    columns = ("planned", "paired", "net_min", "net_max", "joint_gap_min", "joint_gap_max")
    reported = rows(PAPER / "author-data/partial.csv")
    require(len(reported) == len(actual) and
            {r["width"]: tuple(int(r[k]) for k in columns) for r in reported} == actual,
            "reported bounds")
    return total


def cross_tables():
    units = {r["study"]: r for r in rows(evidence_units.DATA / "units.csv")}
    earlier = rows(PAPER / "author-data/effects.csv")
    require({r["study"] for r in earlier} == {"competing", "bound", "third", "tolerance", "prices"}
            and len(earlier) == 5, "earlier endpoints")
    for r in earlier:
        u = units[r["study"]]
        for a, b in (("first", "first"), ("second", "second"), ("denominator", "opportunities"),
                     ("scenes", "scenes"), ("nonzero_scenes", "informative_scenes"),
                     ("net", "net"), ("exact_two_sided", "design_tail")):
            require(r[a] == u[b], "endpoint " + r["study"])
    panels = [c for c in rows(PRICES / "conditions.csv") if c["scope"] == "available"]
    geo = read(PRICES / "environment.json")
    partial = check_interruption(units, panels, geo["v45_up"])
    results = {}
    for study, names in (("prices", ("v44_up",)), ("interrupted", ("v45_up",)),
                         ("exchange", ("v46_same", "v46_up"))):
        lines = [c for c in panels if c["panel"] in names]
        n, old, blank, gap = [sum(int(c[k]) for c in lines) for k in ("pairs", "old", "blank_old", "joint_gap")]
        u = units[study]
        require((n, old, blank) == (int(u["scenes"]), int(u["first"]), 0), "menu counts")
        results[study] = (n, old, gap)
    # The comparison arm changes. Check both margins separately before comparing differences.
    primary = read(exchange_tables.ROOT / "contrast.json")
    require(primary["test"]["two_sided"] == units["exchange"]["design_tail"], "history exchange tail")
    comp = [c for c in rows(exchange_tables.ROOT / "comparisons.csv")
            if c["width"] == "multiple" and c["prices"] == "both" and c["left"] == "costly_history"]
    require(len(comp) == 2 and {c["right"] for c in comp} == {"cheap_history", "off"}, "shared comparison")
    n, old, gap = results["exchange"]
    for c in comp:
        require(tuple(int(c[k]) for k in ("n", "both", "left_hits", "right_hits", "price_delta_on_joint"))
                == (n, n, old, 0, gap), "two exchange references")
    return results, partial


def check():
    evidence_units.verify(evidence_units.DATA)
    exchange_tables.check()
    price_ladders.verify()
    require(menu_sensitivity.OUTPUT.read_text(encoding="utf-8") == menu_sensitivity.table(),
            "hypothetical design")
    results, partial = cross_tables()
    print("Verified assignment tails, overlap ranges and repeated comparisons.")
    print("Available menu pairs, old choices and total paired gaps", results)
    print("Interrupted planned, observed, net limits and conditional joint gap limits", partial)


if __name__ == "__main__":
    check()
