"""Analysis of the audited v72 practice interruption, after all panels close.

The original complete-panel estimators remain frozen. This module covers only
the documented loss of owner 13 in g31-route. It accepts replayed reports.
"""
from collections import Counter

from . import structure72_design as d, structure72_score as full
from .awm64_score import indexed
from .schedule_offers import require
from .structure72_split import CELL, MISSING, PRIOR_COUNT, STOP, partition


def _histories(groups, report):
    histories = []
    for g, h, blocks in indexed(groups, report):
        old = d.anchors(g)[0]
        choices = {}
        for (width, changed), block in blocks.items():
            require(set(block) == set(d.ARMS))
            job = d.job(g, item=dict(width=width, changed=changed))
            legal = d.feasible(g["domain"], job)
            best = min(legal.values())
            for arm, value in block.items():
                plan, ok, cost = value["plan"], value["delivered"], value["cost"]
                require(ok == (plan in legal) and (not ok or cost == legal[plan]))
                require((cost is None) == (plan is None))
                choices[width, changed, arm] = dict(delivered=ok, old=ok and plan == old,
                                                    optimal=ok and cost == best,
                                                    absent=plan is None, cost=cost)
        require(len(choices) == 32 and len(h["old"]) == 2)
        histories.append(dict(practice_wins=sum(a["delivered"] for a in h["old"]),
                              available={a: h["notes"][a] is not None for a in d.ARMS[1:]},
                              decisions=choices))
    require(len(histories) == 31)
    return histories


def _accounting(plan, groups, report):
    """Keep the unanswered practice outside the terminal and retry counts."""
    before, excluded, allowed = partition(plan)
    skipped = {g["writing"]["awm_lm"] for g, h in zip(groups, report["histories"], strict=True)
               if not any(a["delivered"] for a in h["old"])}
    calls = report["audit"]
    slots = {r["slot"] for r in calls}
    require(len(slots) == len(calls) and slots == (before | allowed.keys()) - skipped)
    require(not slots.intersection(excluded) and STOP in excluded)
    phases = {k: v["phase"] for k, v in d.slots(plan).items()}
    for g in groups:
        phases.update({slot: "write_" + arm for arm, slot in g["writing"].items()})
    fields = ("input_tokens", "output_tokens", "reasoning_tokens")
    ledger = {"practice_unresolved": dict(n=1, status={"TimeoutError": 1}, reported={},
                                          unknown=dict.fromkeys(fields, 1))}
    for call in calls:
        attempts = call["physical_attempts"]
        require(call["model"] == plan["model"] and attempts)
        if call["slot"] in before:
            require(len(attempts) == 1)
        for i, attempt in enumerate(attempts):
            phase = phases[call["slot"]] + ("_final" if i + 1 == len(attempts) else "_failed_attempt")
            row = ledger.setdefault(phase, dict(n=0, status=Counter(), reported=Counter(), unknown=Counter()))
            row["n"] += 1
            row["status"][attempt["status"]] += 1
            for key in fields:
                value = attempt["usage"][key]
                if value is None:
                    row["unknown"][key] += 1
                else:
                    require(type(value) is int and value >= 0)
                    row["reported"][key] += value
    n = sum(r["n"] for r in ledger.values())
    require(n <= d.CAP and len(before) + 1 == PRIOR_COUNT and ledger["test_final"]["n"] == 992)
    return dict(logical=len(calls) + 1, attempts=n, unresolved=1, terminal=len(calls),
                attempts_before=PRIOR_COUNT, attempts_after=n - PRIOR_COUNT, by_phase=ledger,
                unneeded_inductions=len(skipped), unopened_dependents=len(excluded) - 1)


def score(report):
    """Describe the 31 intact histories. Bound the missing three primary pairs."""
    plan = d.build(CELL)
    groups = [g for g in plan["groups"] if g["owner"] != MISSING]
    histories = _histories(groups, report)
    complete = [h for h in histories if all(h["available"].values())]
    panel = full.panel(histories)
    wide = panel["reversed_multi"]
    require(wide["assigned"] == 93)
    observed = wide["versus_facts"]["procedure"]["old_delta"]
    for pair in wide["versus_facts"].values():
        lo, hi = pair["conservative_bounds"]
        pair["planned_switch_bounds"] = [lo - 3, hi + 3]
    primary = dict(observed_delta_count=observed, observed_n=93, missing_pairs=3, planned_n=96,
                   planned_difference_bounds=[(observed - 3) / 96, (observed + 3) / 96],
                   exact_p=None, interval=None)
    return dict(cell=CELL, model=plan["model"], domain=d.CELLS[CELL][1], partial=True,
                planned_histories=32, missing_histories=1, heldout_unobserved=32,
                practice_success_counts=dict(Counter(str(h["practice_wins"]) for h in histories)),
                available={a: sum(h["available"][a] for h in histories) for a in d.ARMS[1:]},
                assigned=panel, all_notes=full.panel(complete) if complete else None,
                primary=primary, accounting=_accounting(plan, groups, report))


def joined(scores):
    """Apply the original gate to nine complete panels within the ten-test family."""
    require(set(scores) == set(d.CELLS))
    raw = {}
    for cell, r in scores.items():
        require(cell == r["cell"] and (r["model"], r["domain"]) == d.CELLS[cell])
        effect = r["primary"]
        n = r["assigned"]["reversed_multi"]["assigned"]
        if cell == CELL:
            require(r["partial"] and n == effect["observed_n"] == 93 and effect["planned_n"] == 96)
            require(effect["exact_p"] is None and effect["interval"] is None)
            require(r["accounting"]["unresolved"] == 1 and r["heldout_unobserved"] == 32)
            raw[cell] = 1.0
        else:
            require(not r.get("partial") and effect["n"] == n == 96)
            require(r["assigned"]["histories"] == 32 and 0 <= effect["exact_p"] <= 1)
            raw[cell] = effect["exact_p"]
    adjusted = full.holm(raw)
    adjusted[CELL] = None
    supported = []
    for cell in sorted(set(scores) - {CELL}):
        result = scores[cell]
        paired = result["assigned"]["reversed_multi"]["versus_facts"]["procedure"]
        if (result["primary"]["difference"] > 0 and adjusted[cell] <= .05
                and paired["net_strict_switches"] > 0 and paired["excess"] > 0):
            supported.append(cell)
    eligible = (any(d.CELLS[c][0].startswith("gpt-") for c in supported)
                and any(d.CELLS[c][1] != "rollup" for c in supported))
    return dict(study=d.STUDY, holm=adjusted, family_size=len(raw), holm_placeholder={CELL: 1.0},
                supported=supported, eligible_for_control_review=eligible, cells=scores)
