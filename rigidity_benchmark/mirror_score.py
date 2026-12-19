"""Preregistered bidirectional contrasts. The experimental unit is a paired acquisition block."""
from collections import Counter, defaultdict
from statistics import mean

from .mirror_design import BLOCKS, CELLS, LEVELS, STUDY, schedule
from .post_catalog_score import ARMS, score, sharp_null
from .repair import baseline


def extract(report):
    """Always score by the physical contract, including when B is the stable rule."""
    if report["study"] != STUDY:
        raise ValueError("Wrong study")
    planned = {job["first_slot"]: job for job in schedule()}
    rows = []
    for e in report["episodes"]:
        job = planned.pop(e["first_slot"], None)
        if not job or any(e[k] != v for k, v in job.items()):
            raise ValueError("Unregistered or repeated assignment")
        row = job | {"gate": e["gate"]["gate"], "note_available": e["memory_available"],
                     "baseline_exact": int(baseline(e)["exact"]), "baseline_work": baseline(e)["charged_work"]}
        arms = e["continuations"]
        if row["gate"] == "eligible":
            if set(arms) != set(ARMS):
                raise ValueError("Missing branch after inspection")
            row.update({a: score(e["world"], e["prefix"], arms[a]) for a in ARMS})
        elif set(arms) - {"facts"}:
            raise ValueError("Unexpected branch without inspection")
        rows.append(row)
    if planned or sum(r["gate"] == "eligible" for r in rows) != report["eligible_pairs"]:
        raise ValueError("Missing trial or incorrect number of gates")
    return rows


def paired_grid(rows):
    """Gate on inspection only. Empty support is undefined and never a zero effect."""
    grid, seen = defaultdict(dict), set()
    for r in rows:
        i, l, k = r["block"], r["level"], r["cell"]
        if (not 1 <= i <= BLOCKS or l not in LEVELS or k not in CELLS or (i, l, k) in seen):
            raise ValueError("Unexpected or duplicate cell")
        seen.add((i, l, k))
        if r["gate"] == "eligible":
            grid[i, l][k] = r
    return {key: quartet for key, quartet in sorted(grid.items()) if set(quartet) == set(CELLS)}


def delta(row, field):
    f, p = (row[a][field] for a in ARMS)
    if f not in (0, 1) or p not in (0, 1):
        raise ValueError("Expected binary outcomes")
    return p - f


def contrasts(d):
    """Compare within a current rule and within a learning direction on identical support."""
    result = {**d, "current_A": d["AA"]-d["BA"], "current_B": d["BB"]-d["AB"],
              "learned_A": d["AA"]-d["AB"], "learned_B": d["BB"]-d["BA"],
              "stable": (d["AA"]+d["BB"])/2, "changed": (d["AB"]+d["BA"])/2}
    result["interaction"] = result["stable"]-result["changed"]
    return result


def contrast(rows, field="immediate"):
    grid = paired_grid(rows)
    blocks = defaultdict(list)
    totals = {c: Counter() for c in CELLS}
    for (b, l), quartet in grid.items():
        blocks[b].append((l, {c: delta(quartet[c], field) for c in CELLS}))
        for c, row in quartet.items():
            totals[c].update({a: row[a][field] for a in ARMS})
    by_block, flips = [], []
    for b, cases in blocks.items():
        means = contrasts({c: mean(d[c] for _, d in cases) for c in CELLS})
        by_block.append({"block": b, "levels": [l for l, _ in cases], "effects": means})
        # Both learning orientations have the exact same level support and weight.
        for unchanged, switched in (("AA", "AB"), ("BB", "BA")):
            flips.append([(d[unchanged], d[switched]) for _, d in cases])
    ys = [x["effects"]["interaction"] for x in by_block]
    omit = [mean(ys[:i]+ys[i+1:]) for i in range(len(ys))] if len(ys) > 1 else []
    out = {
        "field": field, "blocks": len(blocks), "quartets": len(grid), "by_block": by_block,
        "eligible": dict(Counter(r["cell"] for r in rows if r["gate"] == "eligible")),
        "matched_counts": {c: dict(t) for c, t in totals.items()},
        "block_mean": contrasts({c: mean(x["effects"][c] for x in by_block) for c in CELLS}) if ys else None,
        "positive_zero_negative": [sum(f(y) for y in ys) for f in (
            lambda y: y > 1e-12, lambda y: abs(y) <= 1e-12, lambda y: y < -1e-12)],
        "leave_one_block_out": [min(omit), max(omit)] if omit else None,
        "quartet_weighted": mean(contrasts(d)["interaction"] for cases in blocks.values() for _, d in cases)
        if ys else None,
    }
    if field == "immediate":
        exact = sharp_null(flips)
        if exact is not None and abs(exact["weighted_sum"]/exact["denominator"]-mean(ys)) > 1e-12:
            raise ValueError("Incorrect randomization weights")
        out["sharp_null"] = exact
    return out


def openness(rows):
    """Replication of the exploratory v11 contrast under changed contracts, fixed at the midpoint."""
    grid = paired_grid(rows)
    complete = [b for b in range(1, BLOCKS+1) if all((b, l) in grid for l in LEVELS)]
    results = {}
    for cells in (("AB",), ("BA",), ("AB", "BA")):
        by_block = {}
        for b in complete:
            levels = [mean(delta(grid[b, l][c], "exact") for c in cells) for l in LEVELS]
            by_block[str(b)] = {"levels": levels, "upper_minus_lower": mean(levels[2:])-mean(levels[:2])}
        diffs = [x["upper_minus_lower"] for x in by_block.values()]
        results["_".join(cells)] = {
            "by_block": by_block, "upper_minus_lower": mean(diffs) if diffs else None,
            "lower": mean(mean(x["levels"][:2]) for x in by_block.values()) if diffs else None,
            "upper": mean(mean(x["levels"][2:]) for x in by_block.values()) if diffs else None,
        }
    return {"complete_blocks": complete, "changed_effects": results}
