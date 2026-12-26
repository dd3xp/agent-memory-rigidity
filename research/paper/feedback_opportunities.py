"""Check the independent v10 feedback opportunities against the original weighted outcome."""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import product

from .acquisition_roles import read, require, rows
from .opposed_sources import registration, release


def weighted(pairs):
    """One grouped list per eligible history, with independent signs per assignment."""
    require(pairs and all(1 <= len(ds) <= 4 and set(ds) <= {-1, 0, 1} for ds in pairs),
            "Bad opportunity count")
    steps = [d * (12 // len(ds)) for ds in pairs for d in ds if d]
    observed = sum(steps)
    ways = Counter({0: 1})
    for value in steps:
        counts = Counter()
        for j, n in ways.items():
            counts[j + value] += n
            counts[j - value] += n
        ways = counts
    extreme = sum(n for k, n in ways.items() if abs(k) >= abs(observed))
    return Fraction(observed, 12 * len(pairs)), Fraction(extreme, sum(ways.values()))


def sources():
    root = release(10)
    result = read(root / "result.json")
    plan = read(root / "cross-plan.json")
    check = read(root / "verification.json")
    require(check["status"] == "passed", "Unverified feedback study")
    for f in ("cross-plan.json", "graphs.json", "result.json", "analysis/assignments.csv",
              "analysis/summary.json"):
        digest = sha256((root / f).read_bytes()).hexdigest()
        require(check["public_projection_and_analysis"][f]["sha256"] == digest, "Feedback source")
    require(plan["design_sha256"] == result["design_sha256"] == sha256((root / "graphs.json").read_bytes()).hexdigest()
            and sha256((root / "cross-plan.json").read_bytes()).hexdigest() == result["plan_sha256"],
            "Plan/graph mismatch")
    require(read(registration(10))["study"] == plan["study"] == result["study"] == root.name,
            "Feedback protocol")
    table = rows(root / "analysis/assignments.csv")
    cols = ("cohort", "world", "level", "first_slot", "note_first")
    require(Counter(tuple(r[k] for k in cols) for r in table) ==
            Counter(tuple(str(x[k]) for k in cols) for x in plan["schedule"]), "Schedule changed")
    keys = [(int(r["cohort"]), r["world"], int(r["level"])) for r in table]
    expected = set(product(range(1, 17), ("stable", "changed"), range(1, 5)))
    require(len(keys) == len(expected) and set(keys) == expected, "Missing assignment")
    return table, read(root / "analysis/summary.json")


def feedback():
    table, summary = sources()
    counts = {w: Counter(r["gate"] for r in table if r["world"] == w) for w in ("changed", "stable")}
    require(all(dict(counts[w]) == summary["worlds"][w]["gates"] for w in counts), "Wrong gates")
    require(not counts["stable"]["eligible"], "Stable rejections need separate analysis")
    diffs = defaultdict(list)
    report = summary["worlds"]["changed"]["totals"]
    total = Counter()
    for r in table:
        if r["gate"] != "eligible":
            require(not (r["facts_repeat"] or r["procedure_repeat"]), "Unassigned suffix")
            continue
        for arm in ("procedure", "facts"):
            order = r[arm + "_first_order"]
            require(order in ("", "replay_then_select", "select_then_replay"), "Unexpected order")
            for role, expected in (("repeat", order == "replay_then_select"),
                                   ("no_operation", not order), ("correct", order == "select_then_replay")):
                require(int(r[f"{arm}_{role}"]) == expected, "First operation mismatch")
            for field in ("repeat", "no_operation", "correct", "exact", "extra_work"):
                total[arm, field] += int(r[f"{arm}_{field}"])
        diffs[r["cohort"]].append(int(r["procedure_repeat"]) - int(r["facts_repeat"]))
    require(all(report[a][k] == n for (a, k), n in total.items()), "Feedback margins")
    effect, p = weighted(list(diffs.values()))
    main = summary["primary"]
    pairs = sum(map(len, diffs.values()))
    require(pairs == main["pairs"] and len(diffs) == main["histories"] and
            float(effect) == main["history_mean"] and float(p) == main["randomization"]["p_two_sided"],
            "Original weighted result changed")
    return dict(histories=len(diffs), pairs=pairs, total=total, effect=effect, p=p, counts=counts)
