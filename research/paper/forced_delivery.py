"""v64 delivery benefits and substitution costs, from public aggregates only.

Support for missing answers is conditional on the scoring contract. No answer
is imputed and the unknown fields in the two original releases never change.
"""
from dataclasses import asdict
from fractions import Fraction
from itertools import product
import json

from rigidity_benchmark import awm64_design, openness47_design as jobs
from rigidity_benchmark.awm64_window_public import HOLE, METHODS
from research.paper.delivery_tradeoff import ARMS, Loss, require
from research.paper.forced_accounts import accounts, sum_accounts
from research.paper.policy_loss import envelope, regions


def score_support(setting):
    """Enumerate potential charges, without needing the identity of the missing writer."""
    width, price = setting.split("-")
    sheets = awm64_design.replica()["schedule"]
    support = set()
    for group in sheets:
        item = {"width": int(width), "changed": price == "changed"}
        task = jobs.task(group, item=item)
        feasible = jobs.feasible(task)
        require(len(feasible) == int(width))
        rows = sorted(task["streams"], key=lambda r: r["stream"])
        results = {Loss(0, 1)}  # scored no-action status, not a diagnosis of the timeout
        for ops in product("01", repeat=len(rows)):
            bill = sum(row["prices"][jobs.ORDERS[int(z)]] for row, z in zip(rows, ops, strict=True))
            results.add(Loss(bill, int("".join(ops) not in feasible)))
        support.add(frozenset(results))
    require(len(sheets) == 32 and len(support) == 1)
    return support.pop()


def block(cells, paired, keys):
    totals = {a: sum_accounts(cells[k][a] for k in keys) for a in ARMS}
    require(totals["facts"].observed == 32 * len(keys))
    comparisons = {}
    for arm in METHODS:
        stats = {k: sum(paired[s][arm][k] for s in keys) for k in paired[keys[0]][arm]}
        require(stats["paired"] == totals[arm].observed)
        if stats["paired"] == totals["facts"].observed:
            require(stats["gained"] - stats["lost"] == totals[arm].delivered - totals["facts"].delivered)
            require(stats["joint_gap"] + stats["one_sided_gap"] + stats["rejection_gap"]
                    == totals[arm].paid - totals["facts"].paid)
        comparisons[arm] = stats
    return dict(assigned=32 * len(keys), observed={a: asdict(r) for a, r in totals.items()},
                paired_vs_facts=comparisons)


def differences(ledger, support):
    """Jointly feasible (charge gap, miss gap) lines for each method vs facts."""
    reference = ledger["observed"]["facts"]
    out = {}
    for arm in METHODS:
        row = ledger["observed"][arm]
        missing = ledger["assigned"] - row["observed"]
        require(missing in (0, 1))
        choices = support[HOLE[arm]] if missing else (Loss(0, 0),)
        out[arm] = [
            Loss(row["paid"] + z.bill - reference["paid"],
                 row["observed"] - row["delivered"] + z.unfilled
                 - (reference["observed"] - reference["delivered"]))
            for z in choices
        ]
    return out


def interval(lines):
    """For all lines a+b*x < 0, return the strict lower and upper endpoints."""
    lo = hi = None
    for z in lines:
        if not z.unfilled:
            require(z.bill < 0)
            continue
        root = Fraction(-z.bill, z.unfilled)
        if z.unfilled < 0:
            lo = root if lo is None else max(lo, root)
        else:
            hi = root if hi is None else min(hi, root)
    require(lo is not None and hi is not None and lo < hi)
    return [str(lo), str(hi)]


def reversal(lines, penalty, methods):
    """Require every selected addition cheaper on 3.1 and dearer on 3.5, for both tariffs."""
    by_penalty, by_share = [], []
    for tag, sign in (("3.1", 1), ("3.5", -1)):
        for panels, method in product(lines[tag].values(), methods):
            for diff in panels["all"][method]:
                by_penalty.append(Loss(sign * diff.bill, sign * diff.unfilled))
            # Each tariff has 32 single jobs and 96 multi jobs. Scale to 96
            # orders at a single-solution share x, giving 3*x*S + (1-x)*M.
            (single,) = panels["single"][method]
            for diff in panels["multi"][method]:
                multi = diff.at(penalty)
                by_share.append(Loss(sign * multi, sign * (3 * single.at(penalty) - multi)))
    bounds = interval(by_share)
    require(0 <= Fraction(bounds[0]) < Fraction(bounds[1]) <= 1)
    return dict(penalty_at_equal_widths=interval(by_penalty), example_penalty=penalty,
                single_share_at_example=bounds, strict_endpoints=True)


def observed_change(ledger, method):
    """No assumption about missing scores is allowed for this contrast."""
    fact, memory = (ledger["observed"][k] for k in ("facts", method))
    require(ledger["assigned"] == fact["observed"] == memory["observed"])
    return Loss(memory["paid"] - fact["paid"], fact["delivered"] - memory["delivered"])


def induction_flip(changed, penalty):
    """3.1, changed prices, offline AWM induction versus facts, all cells returned."""
    single, multi = (observed_change(changed[k], "awm_lm") for k in ("single", "multi"))
    all_jobs = Loss(single.bill + multi.bill, single.unfilled + multi.unfilled)
    require(multi.unfilled > 0 > all_jobs.unfilled)
    require(multi.at(penalty) > 0 > single.at(penalty))
    return dict(
        multi_break_even=str(Fraction(-multi.bill, multi.unfilled)),
        equal_widths_break_even=str(Fraction(-all_jobs.bill, all_jobs.unfilled)),
        single_share_break_even_at_example=str(Fraction(
            multi.at(penalty), multi.at(penalty) - 3 * single.at(penalty))),
    )


def describe(lines, penalty):
    def bounds(values):
        amounts = [x.at(penalty) for x in values]
        return [min(amounts), max(amounts)]

    return dict(
        worst_gap_max_of={a: list(map(asdict, envelope(v))) for a, v in lines.items()},
        example_gap={a: bounds(v) for a, v in lines.items()},
    )


def calculate():
    penalty = 20
    support = {k: score_support(k) for k in HOLE.values() if k}
    ledgers, lines, summaries = {}, {}, {}
    for model, (cells, paired) in accounts().items():
        ledgers[model], lines[model], summaries[model] = {}, {}, {}
        for price in ("stable", "changed"):
            single = ["1-" + price]
            multi = [f"{w}-{price}" for w in (2, 8, 16)]
            groups = {"single": single, "multi": multi, "all": single + multi}
            raw = {k: block(cells, paired, idx) for k, idx in groups.items()}
            gaps = {k: differences(v, support) for k, v in raw.items()}
            ledgers[model][price] = {k: raw[k] for k in ("single", "multi")}
            lines[model][price] = gaps
            summaries[model][price] = {k: describe(v, penalty) for k, v in gaps.items()}
    full = {p: regions(dict(d["all"], facts=[Loss(0, 0)])) for p, d in lines["3.5"].items()}
    induction = induction_flip(ledgers["3.1"]["changed"], penalty)
    return dict(
        source="v64", kind="descriptive_environment_costs", model_family="Gemini Flash-Lite",
        assigned_widths=[1, 2, 8, 16], ledgers=ledgers, gaps_vs_facts=summaries,
        missing_support={k: {str(fail): sorted(x.bill for x in choices if x.unfilled == fail)
                             for fail in (0, 1)} for k, choices in support.items()},
        missing_support_key="number of missed deliveries in a hypothetical scored answer",
        best_equal_widths_35=full,
        induction_31_changed=induction,
        procedure_reversal=reversal(lines, penalty, ("procedure",)),
        all_three_reversal=reversal(lines, penalty, METHODS),
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
