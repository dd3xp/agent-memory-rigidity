"""Recompute v72 from public counts. No model, private records or packages required."""
import csv
import hashlib
import io
import json
import math
import sys
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE.parents[1] / "protocols" / "structure-v72.json"
GAP = "g31-route"
ARMS = ("facts", "procedure", "awm_lm", "awm_rule")
PRICES = ("stable", "reversed")
WIDTHS = (1, 2, 8, 16, "multi")
BINS = ("minus3", "minus2", "minus1", "zero", "plus1", "plus2", "plus3")


def require(ok, where):
    if not ok:
        raise ValueError(f"Inconsistent counts in {where}")


def records(name):
    with (HERE / (name + ".csv")).open(encoding="ascii", newline="") as f:
        for r in csv.DictReader(f):
            yield {k: int(v) if v.lstrip("-").isdigit() else v for k, v in r.items()}


def index(name, *keys):
    result = {}
    for r in records(name):
        key = tuple(r[k] for k in keys)
        require(key not in result, (name, key))
        result[key] = r
    return result


def sign_flip(hist):
    """Two-sided exact test. Group writers by absolute contribution before flipping."""
    target = abs(sum(i * n for i, n in hist.items()))
    mass = Counter({0: 1})
    for size in (1, 2, 3):
        n = hist[size] + hist[-size]
        updated = Counter()
        for x, count in mass.items():
            for k in range(n + 1):
                updated[x + size * (2 * k - n)] += count * math.comb(n, k)
        mass = updated
    return Fraction(sum(n for x, n in mass.items() if abs(x) >= target), sum(mass.values()))


def holm(raw):
    result, level = {}, Fraction(0)
    for rank, cell in enumerate(sorted(raw, key=raw.get)):
        level = max(level, min(Fraction(1), raw[cell] * (len(raw) - rank)))
        result[cell] = level
    return result


def percentile(hist, rank):
    for x, count in sorted(hist.items()):
        rank -= count
        if rank <= 0:
            return x
    raise ValueError("Not enough bootstrap draws")


def check_counts(key, arms, pairs, size):
    cell, cohort, tariff, width = key
    facts = arms[key + ("facts",)]
    n = size * (3 if width == "multi" else 1)
    for arm in ARMS:
        idx = key + (arm,)
        x = arms[idx]
        require(n == x["n"] == x["delivered"] + x["absent"] + x["rejected_submissions"], idx)
        require(0 <= x["old"] <= x["delivered"] >= x["optimal"] >= 0, idx)
        require(22 * x["delivered"] <= x["delivered_bill"] <= 34 * x["delivered"], idx)
        if width == 1:
            require(x["old"] == x["optimal"] == x["delivered"], idx)
        elif tariff == "stable":
            require(x["old"] == x["optimal"], idx)
        else:
            require(x["old"] + x["optimal"] <= x["delivered"], idx)
        if arm == "facts":
            continue
        p = pairs[idx]
        require(n == p["n"] == p["joint"] + p["nonjoint"], idx)
        require(x["delivered"] == p["joint"] + p["gained_delivery"], idx)
        require(facts["delivered"] == p["joint"] + p["lost_delivery"], idx)
        require(p["old_delta"] == x["old"] - facts["old"] == p["to_A"] - p["from_A"], idx)
        net = p["optimal_to_A"] - p["A_to_optimal"]
        require(net == p["net_strict_switches"] and p["low"] == net - p["nonjoint"]
                and p["high"] == net + p["nonjoint"], idx)
        require(p["higher"] + p["lower"] <= p["joint"], idx)
        require(p["excess"] == p["arm_bill_joint"] - p["facts_bill_joint"], idx)
        for count, writers in (("optimal_to_A", "writers_to_A"), ("A_to_optimal", "writers_from_A")):
            require(0 <= p[writers] <= min(size, p[count]) and p[count] <= p[writers] * (n // size), idx)
        if tariff == "reversed" and width != 1:
            require(p["optimal_to_A"] <= min(p["to_A"], p["higher"]), idx)
            require(p["A_to_optimal"] <= min(p["from_A"], p["lower"]), idx)


def check_multi(table):
    for key, r in table.items():
        cell, cohort, price, width, arm = key
        if width == "multi":
            for k, v in r.items():
                if type(v) is int and not k.startswith("writers_"):
                    expected = sum(table[cell, cohort, price, w, arm][k] for w in (2, 8, 16))
                    require(v == expected, (key, k))


def check_usage(histories):
    totals = Counter()
    by_cell = index("usage", "cell", "phase")
    require({k[0] for k in by_cell} == set(histories), "usage")
    for cell, h in histories.items():
        rows = {k[1]: r for k, r in by_cell.items() if k[0] == cell}
        count = h["histories"]
        phases = {"practice_final": 2 * count, "test_final": 32 * count,
                  "write_awm_lm_final": count - h["no_wins"], "write_procedure_final": count}
        if cell == GAP:
            phases["practice_unresolved"] = 1
        if cell in ("g35-schedule", "l56-schedule"):
            phases["test_failed_attempt"] = 2
        require({k: r["attempts"] for k, r in rows.items()} == phases, cell)
        require(sum(phases.values()) <= 1280, cell)
        for phase, row in rows.items():
            n = row["attempts"]
            require(n == sum(row[k] for k in ("completed", "http503", "overload_stream", "unresolved")), cell)
            require(row["completed"] == (n if phase.endswith("_final") else 0), cell)
            for field in ("input", "output", "reasoning"):
                missing = row[field + "_unknown"]
                require(0 <= missing <= n and (row[field + "_reported"] == "") == (missing == n), cell)
            totals.update({k: v for k, v in row.items() if type(v) is int})
    require((totals["attempts"], totals["completed"], totals["unresolved"],
             totals["http503"], totals["overload_stream"]) == (11489, 11484, 1, 3, 1), "transport")


def check_reference(spec):
    """Verify both preregistered historical references outside the new family."""
    refs = spec["references"]
    folder = HERE.parent / refs["release"]

    def get(name):
        raw = (folder / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == refs[name], name)
        return json.loads(raw)

    old = get("main-aggregates.json")["models"][spec["models"]["g35"]]
    main = old["scientific"]["assigned"]["changed_multi"]
    require([main["totals"][a]["old"] for a in ARMS] == [1, 18, 0, 0], "v64 3.5")
    r = main["versus_facts"]["procedure"]
    require((r["optimal_to_old"], r["old_to_optimal"], r["joint"], r["excess"]) == (17, 0, 94, 202), "v64 3.5")
    earlier = get("three-window-tables.json")
    require((earlier["observed"], earlier["unknown"]) == (1022, 2), "v64 3.1")
    for a, n, cost in zip(ARMS[1:], (95, 96, 96), (-8, -4, -8)):
        m = earlier["methods"][a]
        require(m["observed_net"] == 0 and m["net_bounds"] == [0, 96 - n], a)
        require(m["bills"]["n"] == n and m["bills"]["excess"] == cost, a)


def format_number(value):
    return f"{float(value):.8g}"


def reproduce():
    spec = json.loads(PROTOCOL.read_bytes())
    check_reference(spec)
    histories = {k[0]: v for k, v in index("histories", "cell").items()}
    require(set(histories) == set(spec["cells"]) and len(histories) == 10, "registry")
    check_usage(histories)
    cols = ("cell", "cohort", "price", "width", "arm")
    arms, pairs = index("arms", *cols), index("pairs", *cols)
    boot = index("bootstrap", "cell", "net")
    require({k[0] for k in boot} == set(histories) - {GAP}, "bootstrap coverage")
    keys = set()
    results, raw = {}, {}
    for cell, h in histories.items():
        size = h["histories"]
        require(h["no_wins"] + h["one_win"] + h["two_wins"] == size == 32 - (cell == GAP), cell)
        require(h["procedure"] == h["awm_rule"] == size and h["all_notes"] == h["awm_lm"], cell)
        samples = {"observed": size}
        if h["all_notes"] < size:
            samples["all_notes"] = h["all_notes"]
        for cohort, price, width in product(samples, PRICES, WIDTHS):
            key = cell, cohort, price, width
            check_counts(key, arms, pairs, samples[cohort])
            keys.add(key)
        k = cell, "observed", "reversed", "multi"
        p = pairs[k + ("procedure",)]
        hists = {i: h[v] for i, v in enumerate(BINS, -3)}
        require(all(y >= 0 for y in hists.values()) and sum(hists.values()) == size, cell)
        delta = sum(i * n for i, n in hists.items())
        require(delta == p["old_delta"], cell)
        row = dict(cell=cell, n=p["n"], facts_A=arms[k + ("facts",)]["old"],
                   procedure_A=arms[k + ("procedure",)]["old"], delta=delta,
                   pp=format_number(100 * delta / p["n"]), ci_low_pp="", ci_high_pp="",
                   bound_low_pp="", bound_high_pp="", exact_p="", holm_p="",
                   optimal_to_A=p["optimal_to_A"], A_to_optimal=p["A_to_optimal"],
                   joint=p["joint"], excess=p["excess"], mean_excess=format_number(p["excess"] / p["joint"]))
        results[cell] = row
        if cell == GAP:
            raw[cell] = Fraction(1)  # Correction slot only. No p-value for this cell.
            row.update(bound_low_pp=format_number(100 * (delta - 3) / 96),
                       bound_high_pp=format_number(100 * (delta + 3) / 96))
        else:
            raw[cell] = sign_flip(hists)
            dist = {net: v["draws"] for (c, net), v in boot.items() if c == cell}
            require(sum(dist.values()) == 20000 and min(dist.values()) > 0, cell)
            row.update(exact_p=format_number(raw[cell]), ci_low_pp=format_number(100 * percentile(dist, 500) / 96),
                       ci_high_pp=format_number(100 * percentile(dist, 19500) / 96))
    require(set(arms) == {k + (a,) for k in keys for a in ARMS}, "arm coverage")
    require(set(pairs) == {k + (a,) for k in keys for a in ARMS[1:]}, "pair coverage")
    check_multi(arms)
    check_multi(pairs)
    adjusted = holm(raw)
    supported = []
    for cell, r in results.items():
        if cell != GAP:
            r["holm_p"] = format_number(adjusted[cell])
            if (r["delta"] > 0 and adjusted[cell] <= Fraction(1, 20)
                    and r["optimal_to_A"] > r["A_to_optimal"] and r["excess"] > 0):
                supported.append(cell)
    eligible = any(x.startswith("l") for x in supported) and any(not x.endswith("-rollup") for x in supported)
    return list(results.values()), supported, eligible


def render(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


if __name__ == "__main__":
    table, hits, gate = reproduce()
    if sys.argv[1:] == ["--csv"]:
        sys.stdout.write(render(table))
    else:
        require(not sys.argv[1:], "arguments")
        require((HERE / "primary.csv").read_text(encoding="ascii") == render(table), "primary.csv")
        print(f"Panels {len(table)} | supported {hits} | eligible for manuscript review {gate}")
