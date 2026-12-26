"""Secondary diagnostics for a fixed grid with missing decisions.

This operates on local, verified actions. Only the grouped invoice rows are
a public projection. The history breakdown and paired inputs stay local.
"""
from itertools import product

from rigidity_benchmark.price44_accounting import breakdown
from rigidity_benchmark.price44_analysis import ARMS, count, cross_counts, reversal, totals
from .rebuild import require
from .stopped_prices import summarize


def matched(rows):
    pairs = []
    for i, row in enumerate(rows):
        a, b = (row[k] for k in ARMS)
        if a is None or b is None:
            continue
        net = int(a["old"])-int(b["old"])
        gap = a["price"]-b["price"] if a["delivered"] and b["delivered"] else None
        pairs.append(dict(row, scene=i, primary=net if row["primary"] else None, reuse_delta=net,
                          delivery_delta=int(a["delivered"])-int(b["delivered"]), excess_delta=gap))
    return pairs


def cells(rows):
    """Hold history and task fixed across schedules. Include only observed four-way matches."""
    paired = matched(rows)

    def label(x):
        return x["owner"], x["ledger"], x["width"]

    balanced = {label(p) for p in paired if p["changed"]} & {label(p) for p in paired if not p["changed"]}
    crossed = reversal([p for p in paired if label(p) in balanced])
    priced = [p for p in paired if p["primary"] is not None]
    return dict(both_schedules=cross_counts(crossed),
                both_open=cross_counts([p for p in crossed if p["ledger"] == "growing" and p["width"] > 1]),
                price_decomposition=breakdown(priced), by_group={
                    ("reversed" if changed else "stable")+("_multiple" if multiple else "_single"):
                        count([p for p in paired if p["changed"] == changed and
                               (p["ledger"] == "growing" and p["width"] > 1) == multiple])
                    for changed, multiple in product((False, True), repeat=2)})


def project(rows, public):
    summary = summarize(public)
    authors = {r["owner"] for r in rows}
    require(len(authors) == 6 and len(rows) == 96, "Expecting six admitted writers")
    groups = []
    for cell in public["profile"]:
        change = cell["schedule"] == "reversed"
        q = [p for p in rows if (p["changed"], p["ledger"], p["width"]) ==
             (change, cell["ledger"], cell["width"])]
        require(len(q) == len(authors) and {p["owner"] for p in q} == authors, "Unbalanced allocation")
        require(all(p["primary"] == (change and p["ledger"] == "growing" and p["width"] > 1) for p in q),
                "Unregistered primary contrast")
        compared = count(matched(q))
        require((compared["pairs"], compared["both_deliver"], compared["joint_excess_delta"]) ==
                (cell["complete"], cell["joint"], cell["gap"]), "Inconsistent pairing")
        for arm in ARMS:
            detail = totals([r[arm] for r in q if r[arm] is not None])
            require((detail["n"], detail["delivered"], detail["optimal"], detail["old"]) ==
                    tuple(cell[arm+"_"+k] for k in ("observed", "delivered", "best", "old")),
                    "Different arm margins")
            floor = 34 if change and (cell["ledger"] == "flat" or cell["width"] == 1) else 22
            require(detail["price"] == floor*detail["delivered"]+detail["delivered_excess"]+
                    detail["rejected_price"], "Inconsistent total price")
            groups.append(dict(schedule=cell["schedule"], ledger=cell["ledger"], width=cell["width"],
                               arm=arm, planned=len(q), **detail))
    overall = cells(rows)
    effect = overall["price_decomposition"]
    require((effect["old_vs_cheaper"], effect["cheaper_vs_old"], effect["joint"]["other_contribution"]) ==
            (summary["old_vs_cheaper"], summary["cheaper_vs_old"], summary["other_cost_difference"]),
            "Decomposition does not reconcile")
    return dict(grouped=groups, matched=overall,
                by_history=[cells([r for r in rows if r["owner"] == i]) for i in sorted(authors)],
                leave_one_out=[cells([r for r in rows if r["owner"] != i]) for i in sorted(authors)])
