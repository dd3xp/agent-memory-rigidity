"""Check matched menu summaries against earlier margins. Standard library, offline."""

import csv
import io
import json
from itertools import permutations, product
from pathlib import Path

from .ladder_counts import EDGES, WIDTHS, reduce_panel

ROOT = Path(__file__).resolve().parents[1] / "benchmark-results"
FOLDER = Path("identification-controls/price-ladders")
PILOT = Path("release-v44-priced-rollup")
STOPPED = Path("release-v45-price-replication")
EXCHANGE = Path("release-v46-history-exchange")
INPUTS = (
    PILOT / "opportunities.csv", PILOT / "outcomes.csv",
    STOPPED / "stopped-groups.json", STOPPED / "execution-counts.csv",
    EXCHANGE / "counts.json", FOLDER / "anonymous-panels.json", FOLDER / "environment.json",
)


def _read(root, file):
    source = root / file
    if source.suffix == ".csv":
        return list(csv.DictReader(source.read_text(encoding="utf-8").splitlines()))
    return json.loads(source.read_bytes())


def _check(valid):
    if not valid:
        raise ValueError("Inconsistent, incomplete or unsupported public counts")


def _pilot(widths, outcomes):
    # Only endpoint prices were chosen. Thus 12 per hit assigns the joint
    # excess by width even though the initial report gives only the total.
    row, = [r for r in outcomes if (r["schedule"], r["options"]) == ("reversed", "multiple")]
    fields = ("pairs", "both_deliver", "off_best", "note_best", "off_only_old", "both_old")
    n, both, off, best, off_old, shared = [int(row[k]) for k in fields]
    hits = int(row["note_only_old"])
    _check(n == both == off == best + hits == 18 and off_old == shared == 0)
    _check(int(row["joint_excess_difference"]) == hits * 12)
    cells = {}
    for r in widths:
        k = r["feasible_plans"]
        _check(k not in cells and int(r["pairs"]) == 6 and int(r["off_costly_old"]) == 0)
        old = int(r["note_costly_old"])
        cells[k] = dict(n=6, old=old, interior=0, gap=12 * old)
    _check(sum(c["old"] for c in cells.values()) == hits)
    return cells


def _stopped(groups, actions):
    cells = {}
    for r in groups["profile"]:
        width = r["width"]
        if (r["schedule"], r["ledger"]) != ("reversed", "growing") or width == 1:
            continue
        n = r["complete"]
        _check(n == r["joint"] == r["note_observed"] == r["off_observed"] == r["off_best"])
        _check(r["planned"] == 6 and r["off_old"] == 0 and str(width) not in cells)
        entries = [a for a in actions if a["schedule"] == "reversed"
                   and a["ledger"] == "growing" and int(a["width"]) == width]
        _check(sorted(a["arm"] for a in entries) == ["note", "off"])
        for a in entries:
            exposed = a["arm"] == "note"
            _check(int(a["n"]) == int(a["delivered"]) == n and int(a["operations"]) == n * 7)
            _check(int(a["price"]) == 22 * n + (r["gap"] if exposed else 0))
            _check(int(a["costly_old"]) == (r["note_old"] if exposed else 0))
            _check(int(a["optimal"]) == (r["note_best"] if exposed else n))
        cells[str(width)] = dict(n=n, old=r["note_old"], gap=r["gap"],
                                 interior=n - r["note_best"] - r["note_old"])
    return cells


def _exchange(report, changed):
    cells = {}
    for trial in report["cells"]:
        if trial["width"] == 1 or trial["changed"] != changed:
            continue
        exposed = trial["arms"]["costly_history"]
        blank = trial["arms"]["off"]
        pair = trial["comparisons"]["first_vs_off"]
        n = trial["count"]
        _check(n == pair["both"] == exposed["delivered"] == blank["delivered"] == 6)
        _check(blank["optimal"] == n and blank["target"] == 0 and blank["charged"] == 22 * n)
        _check(pair["price_delta"] == exposed["charged"] - blank["charged"]
               == exposed["accepted_regret"])
        width = str(trial["width"])
        _check(width not in cells)
        cells[width] = dict(n=n, old=exposed["target"], gap=pair["price_delta"],
                            interior=n - exposed["target"] - exposed["optimal"])
    return cells


def _prices(cell, width):
    _check(all(type(v) is int for v in cell.values()))
    n, hit, middle = (cell[k] for k in ("n", "old", "interior"))
    _check(0 < n <= 6 and 0 <= hit <= n and 0 <= middle <= min(1, n - hit))
    residue = cell["gap"] - hit * 12
    if middle:
        _check(width > 2 and residue in range(2, 12, 2))
    else:
        _check(residue == 0)
    return (0,) * (n - hit - middle) + (residue,) * middle + (12,) * hit


def _range(items):
    return [min(items), max(items)]


def matching_bounds(panel):
    """Try all anonymous couplings of the *common* price histograms.

    Check that a single coupling satisfies all three published comparisons.
    Supply sharp bounds if only the width totals had survived. No likelihood
    or sampling interpretation attaches to distinct feasible couplings.
    """
    prices = [_prices(panel["common"][str(k)], k) for k in WIDTHS]
    n = len(prices[0])
    _check(all(len(col) == n for col in prices))
    attainable = []
    matches = []
    for second, third in product(*[sorted(set(permutations(p))) for p in prices[1:]]):
        rows = [[(int(x == 12), x) for x in row] for row in zip(prices[0], second, third, strict=True)]
        counts = reduce_panel(rows)
        extent = sum(any(x[0] for x in row) for row in rows)
        attainable.append((counts["contrasts"], extent))
        if counts["contrasts"] == panel["contrasts"]:
            matches.append(extent)
    _check(matches)
    edges = {}
    for first, second in EDGES:
        key = f"{first}-{second}"
        edges[key] = {var: _range([c[key][var] for c, _ in attainable])
                      for var in ("enter", "exit", "higher", "lower")}
    return {"margins_only": edges,
            "histories_ever_old_margins_only": _range([x for _, x in attainable]),
            "histories_ever_old_with_contrasts": _range(matches)}


def distance_bounds(environment, observed_range):
    """What can the bank composition alone tell us without linking any writer?

    Incomplete writers can all be outside the target distance group. High
    counts refer to complete writers only. Each history belongs to one group.
    """
    hist = environment["changed_operations"]
    total = environment["planned"]
    _check(sum(hist.values()) == total and 0 <= observed_range[0] <= observed_range[1] <= total)
    return {
        d: [max(0, observed_range[0] - (total - size)), min(size, observed_range[1])]
        for d, size in hist.items()
    }


def _missing(panel):
    # This bound allows unknown outcomes in both arms. In particular the
    # optimal-blank observation is not exported to missing trials.
    cells = list(panel["available"].values())
    missing = 3 * panel["planned_histories"] - sum(c["n"] for c in cells)
    net = sum(c["old"] for c in cells)
    gap = sum(c["gap"] for c in cells)
    return dict(unobserved_pairs=missing,
                net_old_if_completed=[net - missing, net + missing],
                gap_if_all_missing_jointly_delivered=[gap - 12 * missing, gap + 12 * missing])


def _csv(rows):
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def calculate(root=ROOT):
    widths, results, partial, actions, exchange, panels, geometry = [_read(root, file) for file in INPUTS]
    margins = {"v44_up": _pilot(widths, results), "v45_up": _stopped(partial, actions),
               "v46_up": _exchange(exchange, True), "v46_same": _exchange(exchange, False)}
    _check(panels.keys() == margins.keys() == geometry.keys())
    conditions, steps, limits = [], [], {}
    for name, cells in margins.items():
        data = panels[name]
        _check(data["planned_histories"] == 6 and cells == data["available"])
        _check(set(cells) == set(data["common"]) == {"2", "3", "4"})
        for k in WIDTHS:
            full, matched = cells[str(k)], data["common"][str(k)]
            a, b = list(_prices(full, k)), _prices(matched, k)
            for x in b:
                _check(x in a)
                a.remove(x)
            _check(len(b) >= 6 - sum(6 - c["n"] for c in cells.values()))
            for scope, cell in (("available", full), ("common", matched)):
                n = cell["n"]
                conditions.append(dict(panel=name, scope=scope, width=k, pairs=n,
                                       old=cell["old"], blank_old=0, interior=cell["interior"],
                                       operations_per_arm=7*n, joint_gap=cell["gap"],
                                       from_old=12*cell["old"], other=cell["gap"] - 12*cell["old"]))
        limits[name] = dict(matching_bounds(data), **_missing(data))
        limits[name]["ever_old_compatible_with_bank_sizes"] = distance_bounds(
            geometry[name], limits[name]["histories_ever_old_with_contrasts"]
        )
        for left, right in EDGES:
            key = f"{left}-{right}"
            step = data["contrasts"][key]
            diff = data["common"][str(right)]["gap"] - data["common"][str(left)]["gap"]
            steps.append(dict(panel=name, widths=key, common=data["common"]["2"]["n"],
                              **dict(sorted(step.items())), change_in_total_gap=diff))
    return {"conditions.csv": _csv(conditions), "transitions.csv": _csv(steps),
            "uncertainty.json": json.dumps(limits, indent=2, sort_keys=True) + "\n"}


def verify(root=ROOT):
    for name, content in calculate(root).items():
        _check((root / FOLDER / name).read_text(encoding="utf-8") == content)


if __name__ == "__main__":
    verify()
    print("Verified observed counts, paired contrasts and identification bounds")
