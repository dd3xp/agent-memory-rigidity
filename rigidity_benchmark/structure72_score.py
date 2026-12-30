"""Outcome-blind analysis rules for the ten new cells in the v72 protocol."""
from collections import Counter
from random import Random

from . import structure72_design as d
from .awm64_score import indexed
from .schedule_offers import require


def exact_flip(totals):
    """Conditional on absolute paired history differences, under sign exchangeability."""
    counts = {0: 1}
    for v in totals:
        require(type(v) is int)
        updated = Counter()
        for k, n in counts.items():
            updated[k + v] += n
            updated[k - v] += n
        counts = updated
    threshold = abs(sum(totals))
    return sum(n for k, n in counts.items() if abs(k) >= threshold) / (2 ** len(totals))


def interval(cell, totals):
    require(len(totals) == 32)
    rng = Random(f"{d.STUDY}/{d.SEED}/bootstrap/{cell}")
    draws = sorted(sum(rng.choices(totals, k=32)) for _ in range(20000))
    return [draws[499] / 96, draws[19499] / 96]


def holm(raw):
    adjusted = {}
    floor = 0.
    for rank, name in enumerate(sorted(raw, key=raw.get)):
        floor = max(floor, min(1., (len(raw) - rank) * raw[name]))
        adjusted[name] = floor
    return adjusted


def evidence(plan, report):
    """Minimal action data for scoring, grouped by the actual writer and matched job."""
    histories = []
    for g, h, blocks in indexed(plan["groups"], report):
        old = d.anchors(g)[0]
        stats = {}
        for (width, changed), block in blocks.items():
            require(set(block) == set(d.ARMS))
            minimum = 34 if width == 1 and changed else 22
            for arm, value in block.items():
                ok, cost = value["delivered"], value["cost"]
                absent = value["plan"] is None
                require(not ok or (not absent and minimum <= cost <= 34))
                stats[width, changed, arm] = dict(
                    delivered=ok, old=ok and value["plan"] == old, optimal=ok and cost == minimum,
                    absent=absent, cost=None if absent else cost)
        require(len(stats) == 32)
        histories.append(dict(practice_wins=sum(a["delivered"] for a in h["old"]),
                              available={a: h["notes"][a] is not None for a in d.ARMS[1:]},
                              decisions=stats))
    require(len(histories) == 32)
    return histories


def pair(cases, arm):
    joint = [(i, row["facts"], row[arm]) for i, row in cases
             if row["facts"]["delivered"] and row[arm]["delivered"]]
    to_a = [i for i, f, m in joint if f["optimal"] and not f["old"] and m["old"]]
    from_a = [i for i, f, m in joint if f["old"] and m["optimal"] and not m["old"]]
    costs = [m["cost"] - f["cost"] for i, f, m in joint]
    gap, missing = len(to_a) - len(from_a), len(cases) - len(joint)
    return dict(joint=len(joint), nonjoint=missing, optimal_to_A=len(to_a), A_to_optimal=len(from_a),
                writers_to_A=len(set(to_a)), writers_from_A=len(set(from_a)),
                net_strict_switches=gap, conservative_bounds=[gap - missing, gap + missing],
                excess=sum(costs), mean_excess=sum(costs) / len(joint) if joint else None,
                higher=sum(v > 0 for v in costs), lower=sum(v < 0 for v in costs),
                old_delta=sum(row[arm]["old"] - row["facts"]["old"] for _, row in cases))


def block(histories, widths, changed):
    cases = [(i, {a: h["decisions"][w, changed, a] for a in d.ARMS})
             for i, h in enumerate(histories) for w in widths]
    arms = {}
    for arm in d.ARMS:
        rows = [x[arm] for _, x in cases]
        totals = {key: sum(x[key] for x in rows) for key in ("optimal", "delivered", "old", "absent")}
        totals["delivered_bill"] = sum(x["cost"] for x in rows if x["delivered"])
        totals["rejected_submissions"] = sum(not x["delivered"] and not x["absent"] for x in rows)
        totals["rejection_bill"] = sum(x["cost"] for x in rows if not x["delivered"] and not x["absent"])
        arms[arm] = totals
    return dict(assigned=len(cases), arms=arms, versus_facts={a: pair(cases, a) for a in d.ARMS[1:]})


def panel(histories):
    wide = d.WIDTHS[1:]
    stable = block(histories, wide, False)
    changed = block(histories, wide, True)
    reduction = {a: stable["arms"][a]["old"] - changed["arms"][a]["old"] for a in d.ARMS}
    by_width = {f"{w}-{regime}": block(histories, [w], flip)
                for w in d.WIDTHS for regime, flip in [("stable", False), ("reversed", True)]}
    return dict(histories=len(histories), by_width=by_width, stable_multi=stable, reversed_multi=changed,
                stable_minus_reversed_A=reduction)


def accounting(plan, report):
    phases = {s: v["phase"] for s, v in d.slots(plan).items()}
    for g in plan["groups"]:
        phases.update({slot: "write_" + arm for arm, slot in g["writing"].items()})
    ledger = {}
    for call in report["audit"]:
        phase = phases.pop(call["slot"])
        attempts = call["physical_attempts"]
        require(attempts and call["model"] == plan["model"])
        for i, a in enumerate(attempts):
            label = phase + ("_final" if i == len(attempts) - 1 else "_failed_attempt")
            row = ledger.setdefault(label, dict(n=0, status=Counter(), reported=Counter(), unknown=Counter()))
            row["n"] += 1
            row["status"][a["status"]] += 1
            for k in ("input_tokens", "output_tokens", "reasoning_tokens"):
                v = a["usage"][k]
                if v is None:
                    row["unknown"][k] += 1
                else:
                    require(type(v) is int and v >= 0)
                    row["reported"][k] += v
    require(all(v == "write_awm_lm" for v in phases.values()))
    require(len(phases) == sum(not any(a["delivered"] for a in h["old"]) for h in report["histories"]))
    return dict(logical=len(report["audit"]), attempts=sum(v["n"] for v in ledger.values()),
                unneeded_inductions=len(phases), by_phase=ledger)


def score(cell, report):
    plan = d.build(cell)
    histories = evidence(plan, report)
    complete = [h for h in histories if all(h["available"].values())]
    totals = [sum(h["decisions"][w, True, "procedure"]["old"] - h["decisions"][w, True, "facts"]["old"]
                  for w in d.WIDTHS[1:]) for h in histories]
    assigned = panel(histories)
    require(sum(totals) == assigned["reversed_multi"]["versus_facts"]["procedure"]["old_delta"])
    return dict(cell=cell, model=plan["model"], domain=d.CELLS[cell][1],
                practice_success_counts=dict(Counter(str(h["practice_wins"]) for h in histories)),
                available={a: sum(h["available"][a] for h in histories) for a in d.ARMS[1:]},
                assigned=assigned, all_notes=panel(complete) if complete else None,
                primary=dict(delta_count=sum(totals), n=96, difference=sum(totals)/96,
                             writer_totals=dict(Counter(str(v) for v in totals)),
                             exact_p=exact_flip(totals), interval=interval(cell, totals)),
                accounting=accounting(plan, report))


def joint_summary(scores):
    require(set(scores) == set(d.CELLS))
    adjusted = holm({c: r["primary"]["exact_p"] for c, r in scores.items()})
    supported = []
    for cell, r in sorted(scores.items()):
        require(cell == r["cell"] and (r["model"], r["domain"]) == d.CELLS[cell])
        effect = r["primary"]
        paired = r["assigned"]["reversed_multi"]["versus_facts"]["procedure"]
        require(effect["n"] == r["assigned"]["reversed_multi"]["assigned"] == 96)
        if (effect["difference"] > 0 and adjusted[cell] <= .05
                and paired["net_strict_switches"] > 0 and paired["excess"] > 0):
            supported.append(cell)
    eligible = (any(d.CELLS[x][0].startswith("gpt-") for x in supported)
                and any(d.CELLS[x][1] != "rollup" for x in supported))
    return dict(study=d.STUDY, holm=adjusted, supported=supported, eligible_for_control_review=eligible,
                cells=scores)
