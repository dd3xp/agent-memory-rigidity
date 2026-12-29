"""Audit published marginal counts without reading private trials."""
import json
from pathlib import Path

from research.paper.cue_neighbours import BINS, PRICES, SCOPES


HERE = Path(__file__).resolve().parent


def bill_margins():
    root = HERE.parent / "benchmark-results"
    a = json.loads((root / "release-v65-rollup-relabel/summary.json").read_bytes())
    b = json.loads((root / "release-v66-rollup-keys/summary.json").read_bytes())
    c = json.loads((root / "release-v67-rollup-scope/overlap.json").read_bytes())
    return {
        "v65": [a["science"]["arms"]["procedure"][p]["expensive"] for p in PRICES],
        "v66": [b["science"]["conditions"]["procedure"][p]["all"]["costly"]
                for p in PRICES],
    }, c["only_procedure"][3]


def check_row(row, n, prices):
    cells, histories = row["cells"], row["histories"]
    assert set(cells) == set(histories) == set(BINS)
    assert set(row["aligned"]) == set(BINS[:2])
    assert sum(cells.values()) == row["origins"] <= n * 4 * prices
    unique = row["distinct_histories"]
    assert max(histories.values()) <= unique <= min(n, sum(histories.values()))
    for k in BINS:
        assert 0 <= histories[k] <= cells[k] <= 4 * prices * histories[k]
    for k, count in row["aligned"].items():
        assert 0 <= count <= cells[k]


def check_overlap(a, b, label, joint, n):
    # Invert three overlapping margins into eight nonnegative history counts.
    keys = ("both", "v65_labels", "v66_labels", "both_labels")
    assert set(joint) == set(keys)
    ab, ac, bc, abc = [joint[k] for k in keys]
    bins = [abc, ab - abc, ac - abc, bc - abc,
            a - ab - ac + abc, b - ab - bc + abc, label - ac - bc + abc]
    assert min(bins) >= 0 and sum(bins) <= n


def check(data):
    def count_tree(part):
        if isinstance(part, dict):
            return bool(part) and all(count_tree(v) for v in part.values())
        return type(part) is int and part >= 0

    assert count_tree(data)
    margins, label = bill_margins()
    n = data["histories"]
    assert n == 32 and label == data["all_labels"] == 8
    for version, high in margins.items():
        panels = data[version]
        assert set(panels) == set(SCOPES)
        for rows in panels.values():
            assert set(rows) == {*PRICES, "pooled"}
            pooled = rows["pooled"]
            for key, r in rows.items():
                check_row(r, n, 2 if key == "pooled" else 1)
            for part in ("cells", "aligned"):
                for k, count in pooled[part].items():
                    assert count == sum(rows[p][part][k] for p in PRICES)
            for k in BINS:
                sizes = [rows[p]["histories"][k] for p in PRICES]
                assert max(sizes) <= pooled["histories"][k] <= sum(sizes)
        for price, expected in zip((*PRICES, "pooled"), (*high, sum(high)), strict=True):
            strict, same, proc = (panels[k][price] for k in SCOPES)
            assert proc["origins"] == expected
            assert strict["origins"] == same["origins"] <= expected
            assert strict["distinct_histories"] == same["distinct_histories"]
            assert same["cells"]["control_costly"] == proc["cells"]["control_costly"] == 0
            assert same["cells"]["incomplete"] <= strict["cells"]["incomplete"]
            # Relaxing control requirements cannot reverse a classified pair.
            for part in ("cells", "histories", "aligned"):
                for k in strict[part].keys() & set(BINS[:4]):
                    assert strict[part][k] <= same[part][k] <= proc[part][k]
            for k in BINS[:2]:
                a, b, c = (r["cells"][k] - r["aligned"][k] for r in (strict, same, proc))
                assert 0 <= a <= b <= c
    for scope in ("strict", "procedure"):
        overlap = data[scope + "_overlap"]
        assert set(overlap) == set(BINS[:2])
        for k, joint in overlap.items():
            a, b = (data[v][scope]["pooled"]["histories"][k] for v in margins)
            check_overlap(a, b, label, joint, n)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use standard Python with checks enabled")
    results = json.loads((HERE / "cue-neighbours.json").read_bytes())
    check(results)
    for v in ("v65", "v66"):
        for scope in SCOPES:
            row = results[v][scope]["pooled"]
            print(v, scope, row["origins"], [row["cells"][k] for k in BINS])
