"""Descriptive delivery-versus-work curves for observed paths, without changing agent budgets."""
from argparse import ArgumentParser
from pathlib import Path

from .persistence_analysis import analyze
from .persistence_design import ARMS
from .persistence_score import CURRENT
from .runner import load, save
from .semantic_design import OPERATION_FEE


def support(paths, limits):
    """All assigned paths remain in the denominator, including cheap unfinished ones."""
    return dict(n=len(paths), delivered=sum(v for _, v in paths), work=sum(cost for cost, _ in paths),
                curve=[dict(work=limit, releases=sum(v for c, v in paths if c <= limit)) for limit in limits])


def curves(rows, rejections, optimum, extra):
    complete = [r for r in rows if r["source"] == "eligible" and all(a+"_work" in r for a in ARMS)]
    limits = sorted({optimum, optimum+extra} | {
        r[a+"_work"] for a in ARMS for r in complete if r[a+"_delivered"]})
    def block(values):
        return {a: support([(r[a+"_work"], r[a+"_delivered"]) for r in values], limits) for a in ARMS}
    suffix_limits = sorted({extra} | {
        r[a+"_work"] for r in rejections for a in ("withdraw", "keep") if r[a+"_delivered"]})
    repairs = {a: support([(r[a+"_work"], r[a+"_delivered"]) for r in rejections], suffix_limits)
               for a in ("withdraw", "keep")}
    return dict(supplemental=True, unit="observed work at delivery, with failures retained",
                assigned=len(rows), all_three=len(complete), whole_path_minimum=optimum,
                repair_only_minimum=extra, complete=block(complete),
                by_current={c: block([r for r in complete if r["current"] == c]) for c in CURRENT},
                final_decision_at_matched_rejections=repairs)


def evidence(report, graphs):
    _, rows, pairs = analyze(report, graphs)
    optima = set()
    for e in report["episodes"]:
        if e["inspection"]["source"] != "eligible":
            continue
        for branch in e["branches"].values():
            suffix = branch["second"]["state"]["minimum"]["additional_work"]
            optima.add(e["prefix"]["result"]["charged_work"] + suffix)
    if len(optima) > 1:
        raise ValueError("Incommensurate minimum costs")
    if not optima:
        return dict(supplemental=True, assigned=len(rows), all_three=0, whole_path_minimum=None)
    return curves(rows, pairs, optima.pop(), OPERATION_FEE)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, evidence(load(args.release/"result.json"), load(args.release/"graphs.json")))
