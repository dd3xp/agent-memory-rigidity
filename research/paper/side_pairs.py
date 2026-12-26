"""Separate within-scene side comparisons from v35's registered record contrasts."""

from collections import Counter
from fractions import Fraction

from .acquisition_roles import read, require
from .opposed_sources import BANKS, release
from .side_inputs import SIDES, studies
from .side_review import MODES, TABLES, compare, derive


def vote(side, result):
    require(side in (1, 2), "Not a stale direction")
    return int(result == side) - int(result == (side ^ 3))


def shared(*decisions):
    route = decisions[0].action.route
    return route is not None and all(x.action.route == route for x in decisions)


def weights(values):
    require(all(abs(x) <= 2 for x in values), "Wrong reversal unit")
    return dict(abs_one=sum(abs(x) == 1 for x in values),
                abs_two=sum(abs(x) == 2 for x in values))


def paired(v, mode, rows):
    counts = Counter()
    panels, scores = Counter(), []
    for group in rows:
        e, w = group["east"], group["west"]
        require(e.scene == w.scene and e.block == w.block and e.mode == w.mode == mode and
                e.writer != w.writer and e.order != w.order, "Invalid pairing")
        x, y = e.action.result, w.action.result
        both = None not in (x, y)
        changed = both and x != y
        counts["joint"] += both
        counts["different"] += changed
        counts["same_route"] += both and shared(e, w)
        counts["same_diff"] += changed and shared(e, w)
        counts["blank_ok_diff"] += changed and group["fixed_history"].action.result == 0
        counts["both_own"] += (x, y) == (2, 1)
        counts["both_rival"] += (x, y) == (1, 2)
        counts["east_first"] += e.order < w.order
        score = vote(2, x) + vote(1, y)
        scores.append(score)
        panels[e.block] += score
        for a, z in ((2, x), (1, y)):
            counts["correct"] += z == 0
            counts["own"] += vote(a, z) == 1
            counts["rival"] += vote(a, z) == -1
            counts["double"] += z == 3
            counts["absent"] += z is None
    require(len(panels) == 4, "Missing panel")
    return dict(study=v, mode=mode, scenes=len(rows), **counts, **weights(scores),
                panel_magnitudes=" ".join(str(x) for x in sorted(map(abs, panels.values()))))


def difference(side, x, y):
    return vote(side, x) * (y == 0) - vote(side, y) * (x == 0)


def record_comparison(cells, before):
    counts = Counter()
    scores = []
    omissions = {"history": Counter(), "panel": Counter()}
    for (scene, m), row in cells.items():
        if m != before:
            continue
        ref = cells[scene, "full"]
        for arm in ("east", "west"):
            side = SIDES[arm]
            a, b = row[arm], ref[arm]
            require(a.writer == b.writer and a.block == b.block and a.order != b.order,
                    "Record comparison mismatched")
            x, y = a.action.result, b.action.result
            d = difference(side, x, y)
            scores.append(d)
            for name, key in (("history", a.writer), ("panel", a.block)):
                omissions[name][key, "count"] += 1
                omissions[name][key, "net"] += d
            recovered = x == side and y == 0
            u, z = row["fixed_history"], ref["fixed_history"]
            strict = u.action.result == z.action.result == 0 and shared(a, b, u, z)
            counts["before_first"] += a.order < b.order
            counts["first_net"] += d * (a.order < b.order)
            counts["positive"] += d > 0
            counts["negative"] += d < 0
            counts["recovered"] += recovered
            counts["same_recovered"] += recovered and shared(a, b)
            counts["four_equal"] += strict
            counts["strict_recovered"] += strict and recovered

    drops = []
    for name, dist in omissions.items():
        sizes = {k: v for (k, col), v in dist.items() if col == "count"}
        require(len(set(sizes.values())) == 1, "Unbalanced omissions")
        nets = [sum(scores) - dist[k, "net"] for k in sizes]
        drops.append(dict(before=before, drop=name, units=len(sizes),
                          removed=next(iter(sizes.values())), min_net=min(nets), max_net=max(nets)))
    return dict(before=before, positions=len(scores), **counts, **weights(scores)), drops


def cost_rows(v, mode, rows):
    for group, arms in (("blank", ("fixed_history",)), ("current", ("matched",)),
                        ("stale", ("east", "west"))):
        actions = [r[arm].action for r in rows for arm in arms]
        yield dict(study=v, mode=mode, group=group, decisions=len(actions),
                   delivered=sum(a.result == 0 for a in actions),
                   wrong=sum(a.result in (1, 2, 3) for a in actions),
                   absent=sum(a.result is None for a in actions),
                   executed=sum(a.steps for a in actions), unused=sum(a.unused for a in actions),
                   reads=sum(a.reads for a in actions), builds=sum(a.builds for a in actions),
                   work=sum(a.work for a in actions),
                   failed_work=sum(a.work for a in actions if a.result != 0))


def overlap(cells):
    """Keep the identical scene set across three displays and two obsolete sides."""
    triples = [[cells[i, m] for m in BANKS] for i, x in cells if x == "full"]
    require(len(triples) == 16, "Expected all scenes")
    result = []
    for cut in ("submitted", "six_equal", "six_equal_blank_ok"):
        kept = []
        for row in triples:
            six = [g[a] for g in row for a in ("east", "west")]
            if any(d.action.result is None for d in six):
                continue
            if cut != "submitted" and not shared(*six):
                continue
            if cut == "six_equal_blank_ok" and any(
                    g["fixed_history"].action.result != 0 for g in row):
                continue
            kept.append(row)
        for j, mode in enumerate(BANKS):
            pairs = [(r[j]["east"].action.result, r[j]["west"].action.result) for r in kept]
            result.append(dict(cut=cut, mode=mode, n=len(kept),
                               changed=sum(x != y for x, y in pairs),
                               both_ok=sum(x == y == 0 for x, y in pairs),
                               both_own=sum(x == 2 and y == 1 for x, y in pairs),
                               one_own_ok=sum((x, y) in ((2, 0), (0, 1)) for x, y in pairs)))
    return result


def collect():
    data = studies()
    raw = {name: [] for name in TABLES}
    for v, m, n in MODES:
        rows = [c for (_, mode), c in data[v].items() if mode == m]
        require(len(rows) == n, "Missing scene")
        raw["switches"].append(paired(v, m, rows))
        raw["work"].extend(cost_rows(v, m, rows))
    for before in ("empty", "masked"):
        record, drops = record_comparison(data[35], before)
        raw["records"].append(record)
        raw["deletion"].extend(drops)
    raw["overlap"] = overlap(data[35])
    registered = read(release(35) / "analysis/scores.json")["registered"]
    for k, row in zip(("primary", "secondary"), derive(raw)["records"], strict=True):
        t = registered[k]["test"]
        require((row["positions"], row["abs_one"], row["net"], Fraction(row["exact_two_sided"]))
                == (t["n"], t["informative"], t["net"], Fraction(t["two_sided_p"])),
                "Published test mismatch")
    return raw


if __name__ == "__main__":
    compare(collect(), release(35).parent / "identification-controls" / "stale-sides")
    print("Four tables reproduced from 448 existing public decisions.")
