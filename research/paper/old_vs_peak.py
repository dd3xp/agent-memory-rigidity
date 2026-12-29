"""Check old-operation and maximum-fee indicators from public summaries.

Run python -B -m research.paper.old_vs_peak from the repository root.
The three experiments have separate units. No model responses are inputs.
"""
from collections import Counter
from hashlib import sha256
from itertools import combinations, combinations_with_replacement, permutations, product
import json
from pathlib import Path

from research.paper.exchange_guard import enumerate_plans
from rigidity_benchmark import awm64_design, breadth54_design, openness47_design
from rigidity_benchmark import price46_design, three_pick_geometry

ROOT = Path(__file__).resolve().parents[2] / "research"
RESULTS = ROOT / "benchmark-results"
MAIN = RESULTS / "release-v64-awm-main"
SWAP = RESULTS / "release-v46-history-exchange"
PICKS = RESULTS / "release-v54-better-choices"
WIDTHS = (2, 8, 16)
MODEL = "gemini-3.5-flash-lite"


def check(condition):
    if not condition:
        raise ValueError("Inconsistent public design or counts")


def load(path):
    return json.loads(path.read_bytes())


def schedule(folder, protocol):
    raw = (folder / "plan.json").read_bytes()
    spec = load(ROOT / "protocols" / (protocol + ".json"))
    check(sha256(raw).hexdigest() == spec["plan_sha256"])
    plan = json.loads(raw)
    check(plan["model"] == MODEL)
    return plan["schedule"]


def stable_peak_counts(menus, delivered, optimal, paid):
    """All possible counts given successful bills and per-order menus.

    The few suboptimal deliveries must fit distinct orders. Every remaining
    order allows the cheapest plan. Rejected submissions contribute no hits.
    """
    check(0 <= optimal <= delivered <= len(menus))
    check(all(min(m) == 22 and max(m) == 34 for m in menus))
    possibilities = set()
    for rows in combinations(menus, delivered - optimal):
        for bills in product(*(m - {22} for m in rows)):
            if sum(bills) + optimal * 22 == paid:
                possibilities.add(bills.count(34))
    check(possibilities)
    return possibilities


def main_menus():
    menus = {width: [] for width in WIDTHS}
    jobs = openness47_design
    groups = awm64_design.replica()["schedule"]
    for g in groups:
        old, alternative = (jobs.display(k, g["names"]) for k in (jobs.A, jobs.B))
        for width in WIDTHS:
            stable, changed = (enumerate_plans(jobs.task(g, item=dict(width=width, changed=c)))
                               for c in (False, True))
            check(len(stable) == width and stable.keys() == changed.keys())
            check(stable[old] == 22 and stable[alternative] == 34)
            check(all(stable[v] + changed[v] == 56 for v in stable))
            check(all(22 < value < 34 for v, value in stable.items()
                      if v not in (old, alternative)))
            menus[width].append(set(stable.values()))
    return menus


def main_comparison():
    model = load(MAIN / "main-aggregates.json")["models"][MODEL]
    cells = model["scientific"]["assigned"]["cells"]
    menus = main_menus()
    report = {}
    for arm in awm64_design.ARMS:
        stats = Counter()
        for width in WIDTHS:
            key = f"{width}-stable"
            stable = cells[key]["totals"][arm]
            changed = cells[f"{width}-changed"]["totals"][arm]
            check(cells[key]["n"] == cells[f"{width}-changed"]["n"] == len(menus[width]))
            check(stable["optimal"] == stable["old"])
            f, m, f_only, m_only, _, _ = model["game_bills"][key][
                "procedure" if arm == "facts" else arm]
            paid = f + f_only if arm == "facts" else m + m_only
            peaks = stable_peak_counts(menus[width], stable["delivered"], stable["optimal"], paid)
            stats.update(orders=len(menus[width]), stable_old=stable["old"],
                         stable_delivered=stable["delivered"], changed_delivered=changed["delivered"],
                         stable_peak_min=min(peaks), stable_peak_max=max(peaks),
                         changed_peak_and_old=changed["old"])
        report[arm] = dict(stats)

    # For the same procedure and same task under reversed tariffs, intersect
    # stable-A and changed-A hit sets using the published counts per width.
    bounds = [0, 0]
    for width in WIDTHS:
        n = len(menus[width])
        a, b = (cells[f"{width}-{k}"]["totals"]["procedure"] for k in ("stable", "changed"))
        check(a["delivered"] == a["optimal"] and b["delivered"] == n)
        bounds[0] += max(0, a["old"] + b["old"] - n)
        bounds[1] += min(a["old"], b["old"])
    check(report["procedure"]["stable_peak_max"] == 0)
    return dict(arms=report, procedure_repeat_old_bounds=bounds, procedure_peak_both_prices=0)


def history_swap():
    """Verify the role permutation before using the published three-arm counts."""
    groups = schedule(SWAP, "history-exchange-v46")
    pool = price46_design.blocks()
    for g in groups:
        price46_design.check_group(pool[g["owner"] - 1], g)
    data = load(SWAP / "counts.json")
    check(data["admitted"] == len(groups))
    out = {}
    for changed in (False, True):
        totals = Counter()
        open_cells = [c for c in data["cells"] if c["width"] > 1 and c["changed"] == changed]
        check(sorted(c["width"] for c in open_cells) == [2, 3, 4])
        for cell in open_cells:
            n = cell["count"]
            check(cell["all_delivered"]["count"] == n == len(groups))
            totals["orders"] += n
            for arm, counts in cell["arms"].items():
                check(counts["optimal"] + counts["target"] == counts["delivered"] == n)
                check(counts["charged"] == 22 * n + 12 * counts["target"])
                totals[arm] += counts["target"]
            plus, minus, tie = cell["sign_counts"]
            check(plus + minus + tie == n)
            check(12 * (plus - minus) == cell["comparisons"]["first_vs_second"]["price_delta"])
            totals.update(only_costly_history=plus, only_cheap_history=minus, ties=tie)
        out["changed" if changed else "stable"] = dict(totals)
    persist = sum(x["34"]["history"]["persist"] for x in data["crossover"].values())
    check(persist == out["stable"]["costly_history"] and out["changed"]["costly_history"] == 0)
    return dict(by_price=out, repeated_now_cheapest=persist,
                note_pairs_with_positive_difference=data["block_summary"]["positive"])


def fee_support(groups, cell):
    """Check all possible prices, including the multiplicity at the old price."""
    supports = set()
    for g in groups:
        rates = breadth54_design.menu(g, True, cell["split"], breadth54_design.NEIGHBOR)
        limit = g["limits"][breadth54_design.WIDTHS.index(cell["width"])]
        legal = {k: p for k, (e, p) in three_pick_geometry.evaluate(rates).items()
                 if abs(e) <= limit}
        check(len(legal) == cell["width"])
        check(legal[three_pick_geometry.OLD] == 18 and list(legal.values()).count(18) == 1)
        check(min(legal.values()) == 14 and max(legal.values()) == 22)
        supports.add(frozenset(legal.values()))
    check(len(supports) == 1)
    return supports.pop()


def multisets(row, prices, n):
    """Only delivered amounts enter the comparison. None denotes a miss."""
    k = row["delivered"] - row["old"] - row["optimal"]
    check(k >= 0 and n >= row["delivered"])
    fixed = (14,) * row["optimal"] + (18,) * row["old"]
    for remaining in combinations_with_replacement(sorted(prices - {14, 18}), k):
        bills = fixed + remaining
        if sum(bills) == row["delivered_work"]:
            yield bills + (None,) * (n - row["delivered"])


def matches(arm, other, row):
    joint = [(a, b) for a, b in zip(arm, other, strict=True) if None not in (a, b)]
    return (sum(a for a, b in joint) == row["joint_work"]
            and sum(a < b for a, b in joint) == row["lower"]
            and sum(a == 18 and a > b for a, b in joint) == row["old_vs_cheaper"]
            and sum(a == 18 and a < b for a, b in joint) == row["old_vs_dearer"]
            and sum(a == 18 and b is None for a, b in zip(arm, other)) == row["old_vs_failure"])


def pair_counts(facts, procedure):
    totals = Counter(facts_old=facts.count(18), procedure_old=procedure.count(18),
                     facts_peak=facts.count(22), procedure_peak=procedure.count(22))
    for f, p in zip(facts, procedure, strict=True):
        if None in (f, p):
            totals["outside_joint"] += 1
            continue
        totals["joint"] += 1
        if f == p:
            totals["ties"] += 1
            continue
        group = {(True, True): "both", (True, False): "old",
                 (False, True): "peak", (False, False): "neither"}[18 in (f, p), 22 in (f, p)]
        totals[group + ("_more" if p > f else "_less")] += 1
        totals[group + "_gap"] += p - f
        totals["gap"] += p - f
    return totals


def identified(cell, prices):
    """Permute anonymous bill totals, never the original decisions.

    Since all orders in a cell have the same support, fix the order of the
    facts multiset and enumerate each distinct matching to procedure bills.
    Only release quantities shared by every matching.
    """
    answers = set()
    n = cell["n"]
    for facts in multisets(cell["facts"], prices, n):
        for other in multisets(cell["procedure"], prices, n):
            for procedure in set(permutations(other)):
                if not (matches(facts, procedure, cell["facts"])
                        and matches(procedure, facts, cell["procedure"])):
                    continue
                counts = pair_counts(facts, procedure)
                if (counts["joint"] == cell["joint"] and counts["ties"] == cell["joint_ties"]
                        and counts["gap"] == cell["paid_gap"]):
                    answers.add(tuple(sorted(counts.items())))
    if len(answers) != 1:
        raise ValueError("Empty or ambiguous fee decomposition")
    return Counter(dict(answers.pop()))


def interior_old():
    groups = schedule(PICKS, "better-choices-v54")
    data = load(PICKS / "aggregates.json")
    check(len(groups) == data["admissions"] == 3)
    cells = [c for c in data["cells"] if c["width"] > 1 and c["changed"]]
    check(Counter((c["width"], c["split"]) for c in cells)
          == Counter(product((10, 60, 110, 160), (False, True))))
    totals = Counter()
    for cell in cells:
        check(cell["n"] == len(groups))
        totals.update(identified(cell, fee_support(groups, cell)))
    check(totals["joint"] + totals["outside_joint"] == 24)
    check(totals["gap"] == sum(totals[k + "_gap"] for k in ("old", "peak", "both", "neither")))
    return dict(joint=totals["joint"], ties=totals["ties"], outside_joint=totals["outside_joint"],
                paid_gap=totals["gap"],
                delivered_hits={arm: {label: totals[arm + "_" + label] for label in ("old", "peak")}
                                for arm in ("facts", "procedure")},
                unequal_pairs={group: {k: totals[group + "_" + k] for k in ("more", "less", "gap")}
                               for group in ("old", "peak", "both", "neither")})


def calculate():
    return dict(model=MODEL, v64=main_comparison(), v46=history_swap(), v54=interior_old())


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
