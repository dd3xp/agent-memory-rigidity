"""Offline sensitivity checks on anonymous counts. No third-party packages."""

import csv
import io
import json
from collections import Counter
from fractions import Fraction
from math import comb
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "benchmark-results/identification-controls/evidence-units"
LEVELS = (-2, -1, 0, 1, 2)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def natural(n):
    return type(n) is int and n >= 0


def exact_tail(histogram):
    """Two-sided inclusive random sign tail for fixed scene magnitudes."""
    require(len(histogram) == 5 and all(map(natural, histogram)), "Invalid histogram")
    net = sum(d * n for d, n in zip(LEVELS, histogram))
    ways = Counter({0: 1})
    for d, count in zip(LEVELS, histogram):
        if not d:
            continue
        for _ in range(count):
            fresh = Counter()
            for total, weight in ways.items():
                fresh[total + d] += weight
                fresh[total - d] += weight
            ways = fresh
    return Fraction(sum(w for s, w in ways.items() if abs(s) >= abs(net)), sum(ways.values()))


def alignment_range(margins, observed):
    """Attainable overlap and a combinatorial reference, not an assignment test."""
    low = high = total = 0
    expectation = Fraction()
    mass = {0: Fraction(1)}
    for n, left, right, repeats in margins:
        require(all(map(natural, (n, left, right, repeats))) and n and repeats, "Invalid counts")
        require(max(left, right) <= n, "Incompatible margins")
        lo, hi = max(0, left + right - n), min(left, right)
        low += lo * repeats
        high += hi * repeats
        total += n * repeats
        expectation += Fraction(left * right * repeats, n)
        weights = {
            k: Fraction(comb(left, k) * comb(n - left, right - k), comb(n, right))
            for k in range(lo, hi + 1)
        }
        for _ in range(repeats):
            update = Counter()
            for i, prior in mass.items():
                for k, weight in weights.items():
                    update[i + k] += prior * weight
            mass = update
    require(total and natural(observed) and low <= observed <= high, "Impossible overlap")
    require(sum(mass.values()) == 1 and min(mass) == low and max(mass) == high, "Bad support")
    return dict(n=total, min_overlap=low, max_overlap=high, observed=observed,
                uniform_mean=str(expectation), uniform_mass={str(i): str(v) for i, v in sorted(mass.items())})


def summarize_study(row):
    hist = row["delta_counts"]
    tail = exact_tail(hist)
    scenes = sum(hist)
    net = sum(d * n for d, n in zip(LEVELS, hist))
    stats = row["blocks"]
    p, z, m = (stats[k] for k in ("positive", "ties", "negative"))
    blocks = p + z + m
    require(all(map(natural, (p, z, m))) and blocks > 0, "Check block signs")
    require(stats["net"] == net == row["first"] - row["second"], "Net mismatch")
    require(all(natural(row[k]) for k in ("first", "second", "evaluated", "planned", "opportunities")),
            "Bad counts")
    require(max(row["first"], row["second"]) <= row["opportunities"] <= row["evaluated"],
            "Impossible opportunity count")
    require(0 < scenes <= row["planned"] and p + m <= scenes - hist[2], "Impossible scene count")
    require(row["opportunities"] in (scenes, 2 * scenes), "Invalid scene multiplier")
    require(row["opportunities"] == 2 * scenes or hist[0] + hist[4] == 0, "Excess per scene")
    require(row["sources"] in (blocks, 2 * blocks, 4 * blocks), "Unknown source grouping")
    lo, hi = stats["omit"]
    require(lo <= hi and (lo < net) == bool(p) and (hi > net) == bool(m), "Deletion mismatch")
    require((blocks - 1) * net >= blocks * lo and (blocks - 1) * net <= blocks * hi,
            "Invalid sum of deletion contrasts")
    kind = row["analysis"]
    require(kind in ("registered", "descriptive", "stopped"), "Unknown analysis")
    require((kind == "stopped") == (scenes < row["planned"]), "Check missing scenes")
    require(row["tail"] == (str(tail) if kind == "registered" else ""), "Tail mismatch")
    # Independent signs at the source-block level are hypothetical, not a feature of the design.
    sensitivity = exact_tail([0, m, z, p, 0]) if (p + m and kind == "registered") else None
    return dict(study=row["study"], endpoint=row["endpoint"], analysis=kind,
                evaluation_records=row["evaluated"], source_uses=row["sources"], blocks=blocks,
                first=row["first"], second=row["second"], opportunities=row["opportunities"],
                planned_scenes=row["planned"], scenes=scenes, informative_scenes=scenes - hist[2],
                net=net, design_tail=row["tail"], positive=p, tie=z, negative=m,
                min_omit=lo if blocks > 1 else "", max_omit=hi if blocks > 1 else "",
                hypothetical_block_sign_tail=str(sensitivity) if sensitivity is not None else "")


def crosscheck(data, index):
    panels = data["paired"]
    hits = panels["overlap"]
    left, right = index["repair"], index["bound"]
    a, b = left["first"], right["first"]
    n = left["opportunities"]
    require(n == right["opportunities"] and left["second"] == right["second"] == 0, "Rival check")
    require(all(natural(hits[k]) for k in ("both", "left_only", "right_only", "neither")), "Overlap cells")
    both = hits["both"]
    require(both + hits["left_only"] == a and both + hits["right_only"] == b and
            n == a + b - both + hits["neither"], "Shared margins")
    result = {}
    for label, groups in panels["margins"].items():
        aligned = alignment_range(groups, both)
        require(aligned["n"] == n and sum(x * r for _, x, _, r in groups) == a and
                sum(y * r for _, _, y, r in groups) == b, "Matched denominator")
        result[label] = aligned
    eligible = panels["off_success_in_both"]
    require(all(natural(v) and v <= hits[k] for k, v in eligible.items()), "Invalid common control")
    require(set(hits) == set(eligible), "Missing cell")
    require(sum(eligible.values()) == 2 * panels["delivery"]["repair"]["unique_off_success"],
            "Wrong control count")
    require(eligible["both"] + eligible["left_only"] == panels["delivery"]["repair"]["old_losses"],
            "Loss subset mismatch")
    require(panels["delivery"]["bound"]["old_losses"] == b, "Check bound reference")
    require(set(result) == {"unrestricted", "history", "history_target"}, "Missing alignment check")
    result["jointly_eligible"] = dict(
        opportunities=sum(eligible.values()), repair_hits=eligible["both"] + eligible["left_only"],
        bound_hits=eligible["both"] + eligible["right_only"], losses_in_both=eligible["both"])
    return result


def reuse(index, data):
    """Rows describe overlapping projections. They must not be added."""
    def row(study, projection, appearances, decisions, main):
        require(0 <= main <= decisions <= appearances, "Reuse accounting")
        return dict(study=study, projection=projection, appearances=appearances,
                    distinct_records=decisions, shared_with_focal_records=main)

    for name in ("competing", "repair", "bound"):
        n = index[name]["scenes"]
        # Two directional arms, each using the same off reference.
        yield row(name, "two_stale_vs_off", 4*n, 3*n, 3*n if name == "bound" else 2*n)
    for name in ("prices", "interrupted"):
        n = index[name]["scenes"]
        yield row(name, "price_panel", 2*n, 2*n, 2*n)
    n = index["exchange"]["scenes"]
    yield row("exchange", "high_vs_low_plus_high_vs_off", 4*n, 3*n, 2*n)
    yield row("exchange", "all_three_edges", 6*n, 3*n, 2*n)
    yield row("exchange", "price_panel_high_vs_off", 2*n, 2*n, n)
    total = data["field_control"]["records"]
    require(index["competing"]["evaluation_records"] == data["field_control"]["from_competing"], "Masking rows")
    yield row("competing", "prior_field_masking_control", total, total, index["competing"]["opportunities"])


def delivery_rows(data, index):
    columns = ("unique_off", "unique_off_success", "both", "losses", "rescues", "neither",
               "old_losses", "old_when_off_failed")
    source = data["paired"]["delivery"]
    require(set(source) == {"repair", "bound"}, "Wrong panel")
    for name in ("repair", "bound"):
        require(set(source[name]) == set(columns), "Unexpected delivery fields")
        d = {field: source[name][field] for field in columns}
        require(all(map(natural, d.values())), "Bad delivery data")
        n = index[name]["opportunities"]
        rescues, losses = d["rescues"], d["losses"]
        off = d["unique_off"]
        require(n == 2 * off and n == d["both"] + rescues + losses + d["neither"], "Reused reference")
        require(d["both"] + losses == 2 * d["unique_off_success"], "Reference not paired")
        require(d["old_losses"] <= losses and
                d["old_losses"] + d["old_when_off_failed"] == index[name]["first"], "Invalid old losses")
        yield dict(study=name, comparisons=n, **d, deliveries=d["both"] + rescues,
                   gain=rescues - losses, net_pp=f"{100 * (rescues - losses) / n:.2f}")


def as_csv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def tables(data):
    rows = [summarize_study(row) for row in data["studies"]]
    index = {r["study"]: r for r in rows}
    require(len(index) == len(rows) and len(rows) == 9, "Duplicate or missing study")
    deliveries = list(delivery_rows(data, index))
    paired = crosscheck(data, index)
    for key in ("source_uses", "blocks"):
        require(index["repair"][key] == index["bound"][key], "Different panels")
    uses = sum(r["source_uses"] for r in rows)
    blocks = sum(r["blocks"] for r in rows)
    unique = uses - index["bound"]["source_uses"]
    require(data["provenance"]["distinct_histories"] == unique and
            data["provenance"]["shared_histories"] == index["bound"]["source_uses"], "Check overlap receipt")
    counts = dict(evaluation_records=sum(r["evaluation_records"] for r in rows),
                  history_uses=uses, distinct_histories=unique, block_uses=blocks,
                  distinct_blocks=blocks - index["bound"]["blocks"], matched_overlap=paired)
    return {"units.csv": as_csv(rows), "delivery.csv": as_csv(deliveries),
            "reuse.csv": as_csv(list(reuse(index, data))),
            "support.json": json.dumps(counts, indent=2, sort_keys=True) + "\n"}


def verify(folder):
    source = json.loads((folder / "block-counts.json").read_bytes())
    for name, value in tables(source).items():
        require((folder / name).read_bytes() == value.encode(), "Stale output " + name)


if __name__ == "__main__":
    verify(DATA)
    print("Verified evidence units, delivery and overlap tables.")
