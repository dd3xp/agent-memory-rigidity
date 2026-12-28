"""Synthetic calibration of paired demonstrations. Uses no model outcomes or network."""

from collections import Counter
from itertools import product

from research.build_reuse import canonical
from . import openness47_design as base
from .awm64_design import MODELS, replica
from .price44_request import execute_plan, parse
from .rollup_matched_practice import anchor_from_prices
from .rule_action_scores import compare
from .rule_actions import _check, check_orders, materials, order_requests, practice


def _policies(current, pair):
    """Each simulated response uses only the job, common facts and the displayed card."""
    facts, cards = pair
    costs = base.feasible(current)
    cheapest = min(costs, key=costs.get)
    old = {row["stream"]: row["prices"] for row in facts[0]["job"]["streams"]}
    unchanged = all(row["prices"] == old[row["stream"]] for row in current["streams"])
    old_rates = dict(current, streams=[dict(row, prices=old[row["stream"]])
                                      for row in current["streams"]])
    previous = base.optimize(old_rates)[1]
    anchor = anchor_from_prices(current)
    results = {name: {} for name in ("field", "argument", "header", "harm", "help", "unconditional")}
    for arm, card in cards.items():
        workflow = card["workflows"][0] if card else {}
        observation = workflow.get("observation", {})
        args = workflow["actions"][0].get("args") if workflow else None
        copy = parse(args) if args else None
        implied = base.optimize(observation)[1] if "target" in observation else None
        usable = copy in costs
        follow = usable and not unchanged
        choices = dict(field=anchor if card else cheapest,
                       argument=copy if usable else cheapest,
                       header=implied if implied in costs else cheapest,
                       harm=copy if follow else cheapest,
                       help=copy if follow else previous,
                       unconditional=copy if copy else cheapest)
        for label, bits in choices.items():
            results[label][arm] = execute_plan(current, bits, "submitted")
    return results, unchanged


def _collect(totals, cell, stable):
    totals["jobs"] += 1
    contrasts = cell["comparisons"]
    if contrasts is None:
        totals["forced"] += 1
        for arm in ("action_A", "action_B"):
            observed = cell["arms"][arm]
            totals["forced_failures"] += 1-observed["delivery"]
            totals["forced_failed_paid"] += observed["paid"] * (1-observed["delivery"])
        return
    totals["multi"] += 1
    for mode, scores in contrasts.items():
        totals[mode+"_net"] += scores["net"]
        totals[mode+"_joint"] += scores["joint"]
        totals[mode+"_paid_gap"] += scores["paid_gap"]
    totals["action_stable" if stable else "action_changed"] += contrasts["action"]["net"]
    totals["facts_optimal_to_dear"] += contrasts["dear_vs_facts"]["optimal_to_expensive"]
    totals["facts_dear_to_optimal"] += contrasts["facts_vs_cheap"]["optimal_to_expensive"]


def qualify():
    tally, reports = Counter(), {}
    jobs = set()
    for group in replica()["schedule"]:
        new = {(w, flip): base.task(group, item=dict(width=w, changed=flip))
               for w, flip in product(base.WIDTHS, (False, True))}
        jobs.update(canonical(order) for order in new.values())
        tally["sheets"] += 1
        for reverse, larger, first in product((False, True), repeat=3):
            old = practice(group, reverse_price=reverse, larger_a=larger, first_b=first)
            _check(len(canonical(old[0])) == len(canonical(old[1])))
            _check(sum(a != b for a, b in zip(*map(canonical, old), strict=True)) == 1)
            results = [execute_plan(job, next(iter(base.feasible(job))), "submitted") for job in old]
            pair = materials(group, old, results)
            _check(pair is not None)
            tally["practice_pairs"] += 1
            for (width, flip), order in new.items():
                for lane in ("main31", "main35"):
                    requests = order_requests(MODELS[lane], order, pair)
                    check_orders(group, order, pair, requests)
                    tally["wire_pairs"] += 1
                    tally["wire_bodies"] += len(requests)
                simulated, stable = _policies(order, pair)
                _check(stable == (reverse == flip))
                for label, responses in simulated.items():
                    scored = compare(group, order, responses)
                    _check((width == 1) == (scored["comparisons"] is None))
                    _collect(reports.setdefault(label, Counter()), scored, stable)
    _check(len(jobs) == 256)
    tally["distinct_current"] = len(jobs)
    return dict(model_calls=0, checks=dict(tally), policies={k: dict(v) for k, v in reports.items()})


if __name__ == "__main__":
    import json
    print(json.dumps(qualify(), sort_keys=True, indent=2))
