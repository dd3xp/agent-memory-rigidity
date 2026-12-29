"""Offline routing of whole public v64 cells. No fitted router and no new answers."""
from dataclasses import asdict
from fractions import Fraction
from itertools import product
import json

from rigidity_benchmark.awm64_window_public import HOLE, SETTINGS
from research.paper.delivery_tradeoff import ARMS, Loss, require
from research.paper.forced_accounts import SOURCE, accounts, sum_accounts
from research.paper.forced_delivery import score_support
from research.paper.practice_cue import audit


PENALTY = 20
F, P = "facts", "procedure"
CHANGED_MULTI = ("2-changed", "8-changed", "16-changed")


def rules(cells):
    require(set(cells) == set(SETTINGS))
    fixed = {a: dict.fromkeys(SETTINGS, a) for a in ARMS}
    selectors = {
        "same_prices": lambda x: x.same_prices,
        "midpoint": lambda x: x.midpoint,
        "either": lambda x: x.same_prices or x.midpoint,
    }
    return {**fixed, **{k: {s: P if fn(c) else F for s, c in cells.items()}
                        for k, fn in selectors.items()}}


def old_counts():
    """Use complete facts tables for the reference, including the unpaired facts arm."""
    raw = json.loads((SOURCE / "main-aggregates.json").read_bytes())
    complete = raw["models"]["gemini-3.5-flash-lite"]["scientific"]["assigned"]["cells"]
    windows = json.loads((SOURCE / "three-window-aggregates.json").read_bytes())["methods"]
    result = {"3.1": {}, "3.5": {}}
    for key in CHANGED_MULTI:
        result["3.5"][key] = {a: complete[key]["totals"][a]["old"] for a in ARMS}
        records = {a: row["by_setting"][key] for a, row in windows.items()}
        reference = {r["facts_old"] for r in records.values() if r["n"] == 32}
        require(len(reference) == 1)
        result["3.1"][key] = {F: reference.pop(), **{a: r["memory_old"] for a, r in records.items()}}
    return result


def combine(ledger, route, keys=SETTINGS):
    return sum_accounts(ledger[s][route[s]] for s in keys)


def versus(ledger, pairs, route, reference, keys=SETTINGS):
    """Compare two facts/self routes. Identical logged choices refer to the same draw."""
    paired = both = gained = lost = common = one_side = rejected = 0
    for s in keys:
        a, b = route[s], reference[s]
        if a == b:
            shared = ledger[s][a]
            paired += shared.observed
            both += shared.delivered
            continue
        require({a, b} == {F, P})
        t = pairs[s][P]
        sign = 1 if a == P else -1
        paired += t["paired"]
        both += t["both"]
        gained += t["gained" if a == P else "lost"]
        lost += t["lost" if a == P else "gained"]
        common += sign * t["joint_gap"]
        one_side += sign * t["one_sided_gap"]
        rejected += sign * t["rejection_gap"]
    if paired == 32 * len(keys):
        left, right = (combine(ledger, method, keys) for method in (route, reference))
        require(left.paid - right.paid == common + one_side + rejected)
        require(left.delivered - right.delivered == gained - lost)
    return dict(paired=paired, both=both, gained=gained, lost=lost, joint_bill_gap=common,
                unmatched_delivery_gap=one_side, failed_bill_gap=rejected)


def possible_losses(ledger, routes, support):
    """One possible score per missing cell, shared across all policies using that arm."""
    holes = [(s, a) for s in SETTINGS for a, r in ledger[s].items() if r.observed != 32]
    require(all(HOLE[a] == s and ledger[s][a].observed == 31 for s, a in holes))
    base = {name: combine(ledger, rule) for name, rule in routes.items()}
    for scores in product(*(support[s] for s, _ in holes)):
        scenario = {}
        for name, row in base.items():
            extra = [z for (s, a), z in zip(holes, scores, strict=True) if routes[name][s] == a]
            require(row.observed + len(extra) == 256)
            scenario[name] = Loss(row.paid + sum(z.bill for z in extra),
                                  row.missed + sum(z.unfilled for z in extra))
        yield scenario


def summarize(ledger, pairs, routes, old, support):
    scenarios = list(possible_losses(ledger, routes, support))
    result = {}
    for name, route in routes.items():
        r = combine(ledger, route)
        changed = combine(ledger, route, CHANGED_MULTI)
        losses = [s[name].at(PENALTY) for s in scenarios]
        entry = dict(
            assigned=256, observed=asdict(r),
            costly_old=sum(old[s][route[s]] for s in CHANGED_MULTI),
            changed_multi_observed=changed.observed,
            loss_bounds=[min(losses), max(losses)],
        )
        if set(route.values()) <= {F, P}:
            entry["versus"] = {ref: versus(ledger, pairs, route, routes[ref]) for ref in (F, P)}
            entry["show_procedure"] = 32 * sum(a == P for a in route.values())
        result[name] = entry
    return result


def decision_certificate(cells, ledger):
    """Post hoc bound for 3.5. Each of four input groups can choose either of two arms."""
    strata = {}
    for signal in sorted(set(cells.values())):
        keys = [s for s, c in cells.items() if c == signal]
        left, right = (sum_accounts(ledger[s][a] for s in keys) for a in (F, P))
        require(left.observed == right.observed == len(keys) * 32)
        diff = Loss(right.paid - left.paid, right.missed - left.missed)
        strata["/".join(map(str, map(int, signal)))] = dict(
            jobs=left.observed, self_minus_facts=asdict(diff),
            tie=None if diff.unfilled == 0 else str(Fraction(-diff.bill, diff.unfilled)))
    require(len(strata) == 4)
    return strata


def calculate():
    cells, design = audit()
    routes = rules(cells)
    records, old = accounts(), old_counts()
    support = {s: score_support(s) for s in HOLE.values() if s}
    scores = {m: summarize(ledger, pairs, routes, old[m], support)
              for m, (ledger, pairs) in records.items()}
    return dict(
        kind="v64_recombination_of_released_cells", new_model_calls=0,
        penalty=PENALTY, practice_design_counts=design, original_anchor=1,
        procedure_cells={k: sorted(s for s, a in route.items() if a == P)
                         for k, route in routes.items() if k not in ARMS},
        models=scores, complete_35_by_same_price_and_midpoint=decision_certificate(
            cells, records["3.5"][0]),
    )


if __name__ == "__main__":
    print(json.dumps(calculate(), indent=2, sort_keys=True))
