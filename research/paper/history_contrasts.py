"""Offline extensions of the v64 and v69 studies. Only public aggregates enter."""
from collections import Counter
import json
from math import comb
from pathlib import Path

from rigidity_benchmark.rollup_cue_public import verify_summary
from research.rollup_order_public import decode
from research.rollup_order_review import CHANGES, ROLES, review
from research.paper.exchange_guard import checked, exchange_experiment, service_experiment

ROOT = Path(__file__).resolve().parents[1] / "benchmark-results"
MAIN = ROOT / "release-v64-awm-main"
ORDER = ROOT / "release-v69-rollup-order"
ARMS = ("facts", "procedure", "awm_lm", "awm_rule")
WIDTHS = (2, 8, 16)


def read(path):
    return json.loads(path.read_bytes())


def interval(histogram, scale=1):
    """Exact percentile bootstrap. Resample histories, keeping all their jobs together."""
    n = sum(histogram.values())
    if not n or scale <= 0 or min(histogram.values()) < 0:
        raise ValueError("Invalid histogram")
    distribution = {0: 1}
    for _ in range(n):
        nxt = Counter()
        for total, mass in distribution.items():
            for value, times in histogram.items():
                nxt[total + value] += times * mass
        distribution = nxt
    checked(sum(distribution.values()) == n ** n)
    cumulative = 0
    bounds = []
    for value in sorted(distribution):
        cumulative += distribution[value]
        while len(bounds) < 2 and 40 * cumulative >= (1, 39)[len(bounds)] * n ** n:
            bounds.append(value)
    checked(len(bounds) == 2)
    return dict(n=n, distribution={str(k): v for k, v in histogram.items() if v},
                sum=sum(k * v for k, v in histogram.items()), divisor=n * scale,
                percentile95_numerators=bounds)


def sign_test(plus, minus):
    n = plus + minus
    return min(1, 2 * sum(comb(n, k) for k in range(min(plus, minus) + 1)) / 2 ** n)


def guard(cells, geometry):
    """Counterfactual local correction BEFORE publication, only on known old plans."""
    rows = {}
    for width in WIDTHS:
        cell = cells[f"{width}-changed"]
        x = cell["versus_facts"]["procedure"]
        hist = geometry[str(width)]["saving"]
        checked(len(hist) == 1 and sum(hist.values()) == cell["n"])
        gain = int(next(iter(hist)))
        switch = x["optimal_to_old"]
        checked(switch == x["joint_to_old"] == x["to_old"] and not x["from_old"])
        # Apply the same rule to both arms. Old/old ties cancel by construction.
        saved = gain * switch
        rows[str(width)] = dict(orders=cell["n"], joint=x["joint"],
                                self_old=cell["totals"]["procedure"]["old"],
                                optimal_to_old=switch, cost=x["excess"],
                                corrected_cost=x["excess"] - saved,
                                saved_on_switches=saved)
    return rows


def complete_branch(source, geometry):
    main = source["scientific"]["assigned"]
    cells = main["cells"]
    changed = main["changed_multi"]
    stable = {}
    for arm in ARMS:
        stable[arm] = {k: sum(cells[f"{w}-stable"]["totals"][arm][k] for w in WIDTHS)
                       for k in ("delivered", "old", "optimal")}
    cluster = interval(dict(enumerate(source["net_histograms"]["procedure"], -3)), 3)
    pair = changed["versus_facts"]["procedure"]
    checked(cluster["sum"] == pair["to_old"] - pair["from_old"] == pair["optimal_to_old"])
    checked(cluster["divisor"] == changed["n"] == 96)
    prices = source["price_response"]["assigned"]
    matched = {str(w): prices[str(w)]["compared"]["procedure"] for w in WIDTHS}
    return dict(both_stable=matched, observed=source["support"]["observed"], stable=stable, changed=changed,
                excess_old=cluster, swap_check=guard(cells, geometry),
                single={term: cells["1-" + term]["totals"] for term in ("stable", "changed")},
                exposure=source["exposure"]["analysis"]["spread"])


def incomplete_branch(packet):
    """Use the intact facts/rule pair for facts and each method's own matched support."""
    rows = {}
    for arm in ARMS:
        ref = packet["methods"]["awm_rule" if arm == "facts" else arm]
        key = "facts" if arm == "facts" else "memory"
        row = {}
        for state in ("stable", "changed"):
            jobs = [ref["by_setting"][f"{w}-{state}"] for w in WIDTHS]
            counts = {k: sum(c[key + "_" + k] for c in jobs)
                      for k in ("delivered", "optimal", "old")}
            row[state] = dict(observed=sum(c["n"] for c in jobs), **counts)
        if arm != "facts":
            row["old_bounds"] = ref["net_bounds"]
            row["joint"] = ref["changed_multi"]["joint"]
            row["cost"] = ref["changed_multi"]["excess"]
        rows[arm] = row
    checked(sum(96 - r[t]["observed"] for r in rows.values()
                for t in ("stable", "changed")) == packet["unknown"])
    return dict(methods=rows, observed=packet["observed"], missing=packet["unknown"])


def intervention():
    data = decode((ORDER / "summary.json").read_bytes(), synthetic=False)["data"]
    science = review(data)["science"]
    checked(ROLES == ("procedure", "comparator"))
    contrast = Counter()
    strata = {}
    for k, layer in data["layers"].items():
        # One observation per experience. Controls are distinct across strata.
        by_history = Counter()
        for matrix in layer["diagnostic"].values():
            for (a, b), row in zip(CHANGES, matrix, strict=True):
                delta = int(b == "L") - int(a == "L")
                for (u, v), count in zip(CHANGES, row, strict=True):
                    by_history[delta - int(v == "L") + int(u == "L")] += count
        contrast.update(by_history)
        group = science["by_control"][k]
        counts = {r: [group[r]["prices"]["changed"]["cells"][p]["optimal"]
                      for p in ("early", "near", "after")] for r in ROLES}
        main, control = [counts[r] for r in ROLES]
        check = interval(by_history)
        checked(check["sum"] == main[1] - main[0] - control[1] + control[0])
        strata[k] = dict(counts=counts, interaction=check)
    changed = science["procedure"]["prices"]["changed"]
    switch = changed["moves"]["early-near"]
    up, down, tied = switch["better"], switch["worse"], switch["same"]
    p = sign_test(up, down)
    checked(p == science["primary"]["test"]["two_sided_p"])
    return dict(observed=science["observed"], main=interval({1: up, -1: down, 0: tied}),
                preregistered_p=p, controls=strata, interaction=interval(contrast),
                changed=changed["cells"], stable=science["procedure"]["prices"]["stable"]["cells"],
                joint=switch["joint"], joint_saving=switch["left_extra_cost"],
                total_saving=switch["base_saved"], transitions=switch["transitions"])


def calculate():
    graph = exchange_experiment()
    main = read(MAIN / "main-aggregates.json")["models"]["gemini-3.5-flash-lite"]
    earlier = read(ROOT / "release-v47-openness/counts.json")
    packet = read(ROOT / "release-v65-rollup-relabel/summary.json")
    verify_summary(packet)
    study = packet["science"]
    baseline = {a: sum(c["arms"][a]["old"] for c in earlier["cells"]
                       if c["changed"] and c["width"] in WIDTHS) for a in ARMS[:2]}
    return dict(design="Post hoc offline experiments from released designs and counts",
                geometry=graph, earlier=baseline, complete=complete_branch(main, graph),
                partial=incomplete_branch(read(MAIN / "three-window-aggregates.json")),
                fees=service_experiment(read(MAIN / "fee-aggregates.json")["aggregate"]),
                rename=study["differences"]["procedure_vs_facts"]["tests"],
                placement=intervention())


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
