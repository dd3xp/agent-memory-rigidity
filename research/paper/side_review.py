"""Portable arithmetic checks on aggregate counts only. No model or archive access."""

import csv
import io
from collections import Counter
from fractions import Fraction
from pathlib import Path

TABLES = ("switches", "records", "deletion", "work", "overlap")
MODES = ((34, "default", 32), (35, "empty", 16), (35, "masked", 16),
         (35, "full", 16), (36, "default", 32))


def check(ok):
    if not ok:
        raise ValueError("Inconsistent sufficient statistics")


def tail(magnitudes, observed):
    """Two-sided fraction of independent sign reversals as extreme as observed."""
    counts = {0: 1}
    for size in magnitudes:
        check(type(size) is int and size >= 0)
        if size:
            changed = Counter()
            for total, ways in counts.items():
                changed[total + size] += ways
                changed[total - size] += ways
            counts = changed
    check(observed in counts)
    return str(Fraction(sum(v for k, v in counts.items() if abs(k) >= abs(observed)),
                        sum(counts.values())))


def repeats(row):
    return [1] * row["abs_one"] + [2] * row["abs_two"]


def switches(r):
    n, both, changed = r["scenes"], r["joint"], r["different"]
    missing, vote = r["absent"], r["own"] - r["rival"]
    check(0 <= changed <= both <= n and n - both <= missing <= 2 * (n - both))
    check(r["blank_ok_diff"] <= changed)
    check(0 <= r["same_diff"] <= min(r["same_route"], changed)
          and r["same_route"] - r["same_diff"] <= both - changed)
    check(sum(r[k] for k in ("correct", "own", "rival", "double", "absent")) == 2 * n)
    check(r["both_own"] + r["both_rival"] == r["abs_two"] <= changed)
    weights = repeats(r)
    check(len(weights) <= changed + n - both and r["east_first"] <= n)
    panels = [int(x) for x in r["panel_magnitudes"].split()]
    check(len(panels) == 4 and sum(panels) <= sum(weights))
    # Separate, unrestricted constant prediction in each scene, on joint submissions only.
    return dict(**r, deterministic_max=2 * both - changed, deterministic_n=2 * both,
                net=vote, worst=vote - missing, best=vote + missing,
                scene_reference=tail(weights, vote), panel_reference=tail(panels, vote))


def contrasts(r):
    n, positive, negative = r["positions"], r["positive"], r["negative"]
    net = positive - negative
    check(n == 32 and positive + negative <= n and positive + negative == r["abs_one"]
          and r["abs_two"] == 0)
    check(0 <= r["before_first"] <= n and abs(r["first_net"]) <= r["before_first"]
          and abs(net - r["first_net"]) <= n - r["before_first"])
    check(0 <= r["strict_recovered"] <= min(r["four_equal"], r["same_recovered"])
          and r["same_recovered"] <= r["recovered"] <= positive and r["four_equal"] <= n)
    return dict(**r, after_first=n-r["before_first"], after_net=net-r["first_net"],
                net=net, exact_two_sided=tail(repeats(r), net))


def deletion(r):
    remaining = 32 - r["removed"]
    check((r["drop"], r["units"], r["removed"]) in (("history", 16, 2), ("panel", 4, 8)))
    check(-remaining <= r["min_net"] <= r["max_net"] <= remaining)
    return dict(**r, remaining=remaining, min_rate=str(Fraction(r["min_net"], remaining)),
                max_rate=str(Fraction(r["max_net"], remaining)))


def work(r):
    check(r["delivered"] + r["wrong"] + r["absent"] == r["decisions"])
    check(r["reads"] + r["builds"] <= r["executed"])
    check(r["work"] == 5888*r["reads"] + 512*r["builds"])
    check(0 <= r["failed_work"] <= r["work"] and 0 <= r["delivered"] <= r["decisions"])
    check(r["unused"] >= 0 and r["executed"]+r["unused"] <= 19*r["decisions"])
    return dict(**r, catalog=768*r["decisions"], total=768*r["decisions"]+r["work"],
                failed_total=768*(r["wrong"]+r["absent"])+r["failed_work"])


def overlap(r):
    check(0 <= r["both_own"] + r["one_own_ok"] <= r["changed"] <= r["n"] <= 16)
    check(0 <= r["both_ok"] <= r["n"] - r["changed"])
    return dict(**r, other_diff=r["changed"]-r["both_own"]-r["one_own_ok"],
                excluded=16-r["n"])


def check_nesting(rows):
    size = 16
    for i, cut in enumerate(("submitted", "six_equal", "six_equal_blank_ok")):
        batch = rows[i*3:i*3+3]
        check([(r["cut"], r["mode"]) for r in batch] ==
              [(cut, m) for m in ("empty", "masked", "full")])
        check(len({r["n"] for r in batch}) == 1 and batch[0]["n"] <= size)
        if i:
            for prev, row in zip(rows[i*3-3:i*3], batch):
                check(0 <= prev["changed"] - row["changed"] <= size - row["n"])
        size = batch[0]["n"]
    check(len(rows) == 9)


def derive(raw):
    check(set(raw) == set(TABLES))
    check_nesting(raw["overlap"])
    check(tuple((r["study"], r["mode"], r["scenes"]) for r in raw["switches"]) == MODES)
    check([r["before"] for r in raw["records"]] == ["empty", "masked"])
    check([(r["before"], r["drop"]) for r in raw["deletion"]] ==
          [(m, d) for m in ("empty", "masked") for d in ("history", "panel")])
    check([(r["study"], r["mode"], r["group"], r["decisions"]) for r in raw["work"]] ==
          [(v, m, g, n*k) for v, m, n in MODES for g, k in
           (("blank", 1), ("current", 1), ("stale", 2))])
    for i, r in enumerate(raw["switches"]):
        arms = raw["work"][3*i+2]
        check(arms["delivered"] == r["correct"] and arms["absent"] == r["absent"])
        for key, value in r.items():
            if key not in ("mode", "study", "panel_magnitudes"):
                check(type(value) is int and value >= 0)
    return {name: [fn(r) for r in raw[name]]
            for name, fn in zip(TABLES, (switches, contrasts, deletion, work, overlap))}


def encode(rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("ascii")


def compare(raw, root):
    for name, rows in derive(raw).items():
        if (Path(root) / (name + ".csv")).read_bytes() != encode(rows):
            raise ValueError("Aggregate table mismatch in " + name)
