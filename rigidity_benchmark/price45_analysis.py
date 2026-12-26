"""Offline analysis of the isolated replication. Individual records stay private."""
from collections import defaultdict
from itertools import product

from .analysis import usage_summary
from .price44_accounting import decomposition
from .price44_analysis import ARMS, count, cross_counts, parts, reversal, table
from .price44_enumeration import audit_prices, classify
from .price45_design import ATTEMPT_CAP, LEDGERS, LEVELS, SOURCE, allowed_slots, blocks
from .price45_trial import summarize
from .rollup43_validate import distribution
from .runner import save


def audit(plan, report, score):
    """Re-enumerate columns and prices without using the native acceptance or pricing functions."""
    roster = blocks()
    raw = iter(report["rows"])
    paired = iter(score["pairs"])
    signs = []
    for g, h, e in zip(plan["schedule"], report["histories"], report["enrollment"], strict=True):
        block = roster[g["owner"]-1]
        old, wins = None, 0
        for job, answer in zip(block["old"], h["old"], strict=True):
            prices = audit_prices(g, block, job, "volumes", 4, False)
            single, = [x for x, (ok, _) in prices.items() if ok]
            if (old is not None and single != old) or prices[single][1] != 22:
                raise ValueError("Inconsistent learning task")
            old = single
            expected = prices.get(answer["plan"], (False, 0))
            if expected != (answer["delivered"], answer["cost"]):
                raise ValueError("Acquisition invoice changed")
            wins += int(expected[0])
        admitted = bool(wins and h["note"])
        gate = dict(wins=wins, admitted=admitted, owner=g["owner"], valid_note=bool(h["note"]))
        if e != gate:
            raise ValueError("Enrollment changed")
        if not admitted:
            continue

        steps = iter(g["sequence"])
        for left, right in zip(steps, steps, strict=True):
            if left["scene"] != right["scene"] or {left["arm"], right["arm"]} != set(ARMS):
                raise ValueError("Unmatched scene")
            actions = {}
            for x in (left, right):
                item = next(raw, {})
                if item.get("slot") != x["slot"] or item["owner"] != g["owner"]:
                    raise ValueError("Missing or swapped action")
                actions[x["arm"]] = dict(slot=x["slot"], **item["outcome"])

            w, ledger, changed = (left[k] for k in ("width", "ledger", "changed"))
            prices = audit_prices(g, block, block, ledger, w, changed)
            choices = sorted((cost, p) for p, (ok, cost) in prices.items() if ok)
            floor, best = choices[0]
            eligible = changed and len(choices) > 1
            if (len(choices) != (w if ledger == "growing" else 1)
                    or (len(choices) > 1 and choices[1][0] == floor)
                    or prices[old] != (True, floor+12*int(eligible))):
                raise ValueError("Invalid price reversal")
            arms = classify(actions, prices, old, best, floor)
            note, off = arms["note"], arms["off"]
            delta = int(note["old"])-int(off["old"])
            joint = note["delivered"] and off["delivered"]
            if eligible:
                signs.append(delta)
            expected = dict(owner=g["owner"], scene=left["scene"], ledger=ledger, width=w,
                            changed=changed, previous=old, minimum=floor, cheapest=best, **arms,
                            primary=delta if eligible else None, reuse_delta=delta,
                            delivery_delta=int(note["delivered"])-int(off["delivered"]),
                            excess_delta=note["price"]-off["price"] if joint else None)
            if next(paired, {}) != expected:
                raise ValueError("Pair differs from direct enumeration")
    if list(raw) or list(paired) or distribution(signs) != score["registered"]:
        raise ValueError("Extra data or incorrect reference distribution")
    return dict(plans=128*(12+len(score["pairs"])), matched=len(score["pairs"]), checked=True)


def accounting(plan, report, calls):
    """Measure utilization including failed transports without converting missing usage to zero."""
    allowed = allowed_slots(plan)
    order = [s for g in plan["schedule"] for s in g["acquisition"]]+[r["slot"] for r in report["rows"]]
    if [x["slot"] for x in calls] != order or len(set(order)) != len(order):
        raise ValueError("Audit does not account for every decision")
    buckets = defaultdict(list)
    for c in calls:
        x = allowed[c["slot"]]
        if (any(c[k] != value for k, value in x.items()) or c["model"] != SOURCE
                or not c["physical_attempts"]):
            raise ValueError("Missing or inconsistent call")
        if x["phase"] == "evaluation":
            phase = ("reversed_" if x["changed"] else "stable_")+x["arm"]
        else:
            phase = "write" if x["stage"] == "write" else "learn"
        buckets[phase].append(c)
        buckets["all"].append(c)
    result = {}
    for k, rows in buckets.items():
        retries = [dict(c, physical_attempts=c["physical_attempts"][:-1])
                   for c in rows if len(c["physical_attempts"]) > 1]
        result[k] = dict(usage=usage_summary(rows)[SOURCE],
                         retry_attempts_only=usage_summary(retries).get(SOURCE),
                         reported_high=sum(c["reported_effort"] == "high" for c in rows))
    if result["all"]["usage"]["physical_requests"] > ATTEMPT_CAP:
        raise ValueError("Physical send cap exceeded")
    return result


def analyze(plan, report):
    score = summarize(plan, report)
    checked = audit(plan, report, score)
    pairs = score["pairs"]
    histories = [r["owner"] for r in report["enrollment"] if r["admitted"]]
    old = [r for h in report["histories"] for r in h["old"]]
    register = score["registered"]
    passed = None if register is None else register["net"] > 0 and register["two_sided_p"] <= .05
    conditions = [dict(ledger=k, width=w, changed=c, **count(
        [r for r in pairs if (r["ledger"], r["width"], r["changed"]) == (k, w, c)]))
        for k, w, c in product(LEDGERS, LEVELS, (False, True))]
    crossings = reversal(pairs)
    return dict(registered=register, replication_met=passed, checks=checked,
                enrollment=report["enrollment"], by_condition=conditions, total=count(pairs),
                learning=dict(episodes=len(old), delivered=sum(a["delivered"] for a in old),
                              price=sum(a["cost"] for a in old), operations=sum(a["operations"] for a in old),
                              absent=sum(a["plan"] is None for a in old)),
                **parts(pairs), components=decomposition(pairs),
                by_history=[dict(owner=o, **parts([p for p in pairs if p["owner"] == o])) for o in histories],
                omit_one=[dict(excluding=o, **parts([p for p in pairs if p["owner"] != o]))
                          for o in histories],
                matched=cross_counts(crossings), matched_open=cross_counts(
                    [x for x in crossings if x["ledger"] == "growing" and x["width"] > 1]))


def margins(pairs):
    """Group paired outcomes before export. No participant records or usage fields."""
    outcomes, profile = [], []
    for changed, multiple in product((False, True), repeat=2):
        schedule = "reversed" if changed else "stable"
        cells = [r for r in pairs if r["changed"] == changed and
                 (r["ledger"] == "growing" and r["width"] > 1) == multiple]
        x = count(cells)
        both = sum(p["note"]["old"] and p["off"]["old"] for p in cells)
        neither = len(cells)-x["note_only_old"]-x["off_only_old"]-both
        outcomes.append(dict(schedule=schedule, options="multiple" if multiple else "single",
                             pairs=len(cells), note_only_delivers=x["gains"], off_only_delivers=x["losses"],
                             both_deliver=x["both_deliver"], note_best=x["note"]["optimal"],
                             off_best=x["off"]["optimal"], note_only_old=x["note_only_old"],
                             off_only_old=x["off_only_old"], both_old=both, neither_old=neither,
                             joint_excess_difference=x["joint_excess_delta"]))
    for changed, ledger, width in product((False, True), LEDGERS, LEVELS):
        x = count([p for p in pairs if (p["changed"], p["ledger"], p["width"]) == (changed, ledger, width)])
        profile.append(dict(schedule="reversed" if changed else "stable", ledger=ledger, width=width,
                            feasible_plans=width if ledger == "growing" else 1, pairs=x["pairs"],
                            note_delivered=x["note"]["delivered"], off_delivered=x["off"]["delivered"],
                            note_best=x["note"]["optimal"], off_best=x["off"]["optimal"],
                            note_old=x["note"]["old"], off_old=x["off"]["old"],
                            both_deliver=x["both_deliver"], joint_excess_difference=x["joint_excess_delta"]))
    opportunities = [dict(feasible_plans=x["width"], pairs=x["pairs"], note_costly_old=x["note_old"],
                          off_costly_old=x["off_old"]) for x in profile
                     if x["schedule"] == "reversed" and x["feasible_plans"] > 1]
    matrix = decomposition(pairs)["overall"]["note_by_off"]
    joint = [dict(workflow=k, **cells) for k, cells in matrix.items()]
    return {"outcomes": outcomes, "profile": profile, "opportunities": opportunities, "joint-choices": joint}


def derive(folder, plan, report, calls):
    stats = analyze(plan, report)
    stats["costs"] = accounting(plan, report, calls)
    save(folder/"summary.json", stats)
    for key, rows in margins(summarize(plan, report)["pairs"]).items():
        table(folder/(key+".csv"), rows)
