"""Descriptive overlay for two competing obsolete workflows. No new tests of effects."""

from collections import Counter
from itertools import combinations

from . import record_routes
from .acquisition_roles import encode, read, require
from .opposed_sources import BANKS, DATA, SOURCE, VERSIONS, catalog, panels, release


def vote(output, side):
    return int(output == side) - int(output == (side ^ 3))


def summarize(cells):
    """Two stale arms reuse one off decision. Retain zeros from missing products."""
    counts = Counter()
    for cell in cells:
        base = cell.off == 0
        match = cell.matched == 0
        counts["off_success"] += base
        counts["matched_success"] += match
        counts["matched_rescues"] += match and not base
        counts["matched_losses"] += base and not match
        for side, output in enumerate(cell.pair, 1):
            ok = output == 0
            signed = vote(output, side)
            counts["stale_success"] += ok
            counts["rescues"] += ok and not base
            counts["losses"] += base and not ok
            counts["no_submission"] += output is None
            counts["own"] += signed > 0
            counts["rival"] += signed < 0
            counts["own_losses"] += base and signed > 0
            counts["rival_losses"] += base and signed < 0
            counts["unsubmitted_losses"] += base and output is None
            counts["both_wrong_losses"] += base and output == 3
    n = 2 * len(cells)
    counts["direction"] = counts["own"] - counts["rival"]
    counts["on_off_success"] = counts["own_losses"] - counts["rival_losses"]
    counts["on_off_failure"] = counts["direction"] - counts["on_off_success"]
    counts["delivery_change"] = counts["rescues"] - counts["losses"]
    require(counts["stale_success"] == 2 * counts["off_success"] + counts["delivery_change"],
            "Wrong shared control")
    require(counts["losses"] == sum(counts[k + "_losses"] for k in
            ("own", "rival", "unsubmitted", "both_wrong")), "Lost product partition")
    return dict(scenes=len(cells), blocks=len({x.block for x in cells}), stale=n, **counts)


def keyed(cells):
    result = {(x.block, x.target, x.width): x for x in cells}
    require(len(result) == len(cells), "Repeated scene")
    return result


def match(left, right):
    a, b = keyed(left), keyed(right)
    require(a.keys() == b.keys(), "Changed record comparison")
    return [(x, b[k]) for k, x in a.items()]


def movements(left, right):
    """Separate keeping an already successful reference from improving that reference."""
    aligned = match(left, right)
    rows = []
    for arm in ("off", "matched", "stale"):
        events = []
        for a, b in aligned:
            for side in ((1, 2) if arm == "stale" else (0,)):
                x = a.pair[side - 1] if side else getattr(a, arm)
                y = b.pair[side - 1] if side else getattr(b, arm)
                events.append((x, y, side, a.off == 0, b.off == 0))
        gains = [e for e in events if e[0] != 0 and e[1] == 0]
        losses = [e for e in events if e[0] == 0 and e[1] != 0]
        row = dict(arm=arm, positions=len(events), improve=len(gains), worsen=len(losses),
                   net=len(gains) - len(losses), newly_submitted_correct=sum(x is None for x, *_ in gains),
                   lost_submission=sum(y is None for _, y, *_ in losses))
        for name, subset, direction in (("old_to_correct", gains, 0), ("correct_to_old", losses, 1)):
            relevant = [e for e in subset if e[direction] == e[2]] if arm == "stale" else []
            row[name] = len(relevant) if arm == "stale" else ""
            for a, b, label in ((True, True, "both"), (False, True, "gains"),
                                (True, False, "loses"), (False, False, "neither")):
                row[name + "_off_" + label] = (sum(e[-2:] == (a, b) for e in relevant)
                                               if arm == "stale" else "")
        rows.append(row)
    return rows


def registered_points(version, groups, start="empty"):
    """Preserve original gates, comparison arms, and randomized units."""
    if version == 35:
        return [vote(x, side) * int(y == 0) - vote(y, side) * int(x == 0)
                for a, b in match(groups[start], groups["full"])
                for side, (x, y) in enumerate(zip(a.pair, b.pair), 1)]
    gated = version in (34, 36, 41)
    return [sum(vote(out, k) for k, out in enumerate(c.pair, 1)) if not gated or c.off == 0 else 0
            for c in groups["default"]]


def registered_check(v, groups):
    report = read(release(v) / "analysis/scores.json")["registered"]
    if v == 35:
        compare_histogram(report["secondary"]["test"], registered_points(v, groups, "masked"))
        report = report["primary"]["test"]
    compare_histogram(report, registered_points(v, groups))


def compare_histogram(report, points):
    hist = Counter(points)
    require(report["n"] == len(points) and report["net"] == sum(points) and
            report["counts"] == {str(k): hist[k] for k in range(-2, 3)}, "Registered score mismatch")


def products():
    coverage, outcomes, switches, sources, routes = [], [], [], {}, []
    for version in range(26, 43):
        info, schedule, observed = catalog(version)
        coverage.append(info)
        if version not in VERSIONS:
            continue
        groups, writers = panels(version, schedule, observed)
        source = SOURCE.get(version, version)
        require(sources.setdefault(source, writers) == writers, "Reused author goals changed")
        registered_check(version, groups)
        for mode, cells in groups.items():
            for width in ("all", 1, 2, 3, 4):
                subset = [x for x in cells if width == "all" or x.width == width]
                require(subset, "Width missing")
                outcomes.append(dict(version=version, histories_from=source, mode=mode,
                                     width=width, **summarize(subset)))
        if version == 35:
            routes = record_routes.table(observed)
            for start, end in combinations(BANKS, 2):
                for row in movements(groups[start], groups[end]):
                    switches.append(dict(before=start, after=end, **row))
    return {name: encode(records) for name, records in (
        ("coverage.csv", coverage), ("outcomes.csv", outcomes), ("records.csv", switches), ("routes.csv", routes))}


if __name__ == "__main__":
    for name, text in products().items():
        require((DATA / name).read_bytes() == text, f"Different release {name}")
    print("Verified 17 schedules, six registered score histograms, and descriptive contrasts.")
