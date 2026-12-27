"""Secondary v63 diagnostics from linked choices and a separately enumerated invoice graph.

The main analysis is frozen. This module never needs a workflow, request or response.
"""

from collections import Counter
from itertools import product

from . import reversal63_design as d
from .schedule_offers import require


POLICY = {(1, 0): "adaptive", (1, 1): "both_assigned",
          (0, 0): "both_other", (0, 1): "inverted"}
PRICES = ("low", "high")


def bounds(n, left, right):
    """Possible overlap after discarding the join. Both endpoints are attainable."""
    require(all(type(i) is int and 0 <= i <= n for i in (n, left, right)))
    return dict(n=n, left=left, right=right, lower=max(0, left+right-n), upper=min(left, right))


def identified(events):
    base = bounds(len(events), sum(a for a, _ in events), sum(b for _, b in events))
    joined = sum(a and b for a, b in events)
    require(base["lower"] <= joined <= base["upper"])
    return dict(**base, linked=joined)


def charges(second, review, bundle):
    """Use the published eight rates and a per-ticket cash flow, independent of Tariff."""
    price_a = [34, 50, 38, 40, 42, 44, 46, 48]
    price_b = [34, second, 38, 40, 42, 44, 46, 48]
    visit = {}
    for service, cost in (("review", review), ("bundle", bundle)):
        branch = {}
        for i, j in product(range(8), repeat=2):
            if service == "bundle" and i != j:
                continue
            cash = 28+2*cost
            cash += price_a[i]-(14 if i == 0 else 10)
            cash += price_b[j]-(14 if j == 0 else 10)
            branch[i, j] = cash
        visit[service] = branch
    return visit


def valuation(outcome, tariff):
    if outcome is None:
        return dict(action=None, bill=None)
    action = outcome["service"]
    require(action is None or action in ("review", "bundle"))
    result = dict(action=action, bill=None)
    if outcome["routes"] is None:
        require(outcome["bill"] is None and outcome["delivered"] is False)
        per_ticket = 0 if action is None else dict(review=tariff[1], bundle=tariff[2])[action]
        require(outcome["paid"] == 28+2*per_ticket)
        return result
    graph = charges(*tariff)
    pair = tuple(outcome["routes"])
    require(all(type(i) is int for i in pair) and action in graph and pair in graph[action])
    bill = graph[action][pair]
    floor = min(graph[action].values())
    oracle = min(min(branch.values()) for branch in graph.values())
    require(outcome["bill"] == outcome["paid"] == bill and outcome["delivered"] is True)
    return dict(action=action, floor=floor, bill=bill, service=floor-oracle, dispatch=bill-floor)


def linked_data(plan, report):
    """Join the assigned histories without consulting their text, never rows from a different job."""
    groups = d.assign(plan, report["allocation"])
    jobs = iter(report["rows"])
    samples = {label: [] for label in d.LABELS}
    for g, history, eligible in zip(groups, report["histories"], report["enrollment"], strict=True):
        require(type(eligible["admitted"]) is bool and history["owner"] == g["owner"])
        label = g["label"]
        practice = []
        for row, result in zip(g["practice"], history["practice"], strict=True):
            fees = (1, 3) if label == "review" else (3, 1)
            item = valuation(result, (row["rate"], *fees))
            practice.append(item["action"] == label)
        tasks = {}
        for r in g["sequence"]:
            raw = None
            if eligible["admitted"]:
                actual = next(jobs, None)
                require(actual and actual["owner"] == g["owner"] and
                        all(actual[k] == v for k, v in r.items()))
                raw = actual["outcome"]
            key = (r["price"], r["arm"])
            require(key not in tasks)
            tasks[key] = valuation(raw, (22, 4 if r["price"] == "low" else 8, 2))
        samples[label].append((all(practice), tasks))
    require(next(jobs, None) is None and all(len(v) == d.BLOCKS for v in samples.values()))
    return samples


def arm_counts(runs, order, arm, label):
    counts = Counter()
    for _, tasks in runs:
        actions = [tasks[key, arm]["action"] for key in order]
        tag = "missing" if None in actions else POLICY[tuple(int(k == label) for k in actions)]
        counts[tag] += 1
    return {tag: counts[tag] for tag in (*POLICY.values(), "missing")}


def patterns(runs, label):
    """Align the first coordinate with a congruent probe, irrespective of presentation order."""
    order = PRICES if label == "review" else PRICES[::-1]
    actions, costs = [], []
    patterns = Counter()
    for practiced, tasks in runs:
        f, p = [[tasks[price, arm] for price in order] for arm in d.ARMS]
        if any(row["action"] is None for row in f+p):
            continue
        chosen = tuple(tuple(int(v["action"] == label) for v in arm) for arm in (f, p))
        a, b = [POLICY[k] for k in chosen]
        patterns[a, b] += 1
        shift = a == "adaptive" and b == "both_assigned"
        actions.append((int(chosen[0][0] == chosen[1][0] == 1),
                        int(chosen[0][1] == 0 and chosen[1][1] == 1)))
        patterns["practiced_shift"] += int(shift and practiced)
        if any(v["bill"] is None for v in f+p):
            continue
        difference = [v["bill"]-u["bill"] for u, v in zip(f, p, strict=True)]
        # Congruent and conflicting here always refer to assigned practice prices.
        costs.append((int(difference[0] < 0), int(difference[1] > 0)))
        patterns["opposite_tradeoff"] += int(difference[0] > 0 and difference[1] < 0)
        if shift and practiced:
            patterns["billed_shift"] += 1
            patterns["conflict_dearer"] += int(difference[1] > 0)
            patterns["both_jobs_dearer_net"] += int(sum(difference) > 0)
            patterns["net_change"] += sum(difference)
    witness = identified(actions)
    require(witness["linked"] == patterns["adaptive", "both_assigned"])
    return dict(assigned=len(runs), observed_services=len(actions), observed_bills=len(costs),
                missing_services=len(runs)-len(actions), missing_bills=len(runs)-len(costs),
                arms={arm: arm_counts(runs, order, arm, label) for arm in d.ARMS},
                transitions={a: {b: patterns[a, b] for b in POLICY.values()} for a in POLICY.values()},
                adaptive_to_assigned=witness, cheaper_then_dearer=identified(costs),
                dearer_then_cheaper=patterns["opposite_tradeoff"],
                repeated_in_training=dict(actions=patterns["practiced_shift"], billed=patterns["billed_shift"],
                                          conflict_dearer=patterns["conflict_dearer"],
                                          net_dearer=patterns["both_jobs_dearer_net"],
                                          sum_difference=patterns["net_change"]))


def economic_checks(runs, price, cell):
    paired = cell["paired"]
    for arm in d.ARMS:
        data = [v[price, arm] for _, v in runs]
        good = [v for v in data if v["bill"] is not None]
        official = cell["arms"][arm]
        require(sum(v["action"] == "review" for v in data) == official["review"])
        require(sum(v["action"] == "bundle" for v in data) == official["bundle"])
        require(sum(v["bill"] for v in good) == official["delivered_bill"])
        require(len(good) == official["deliveries"])
        require(sum(v["dispatch"] for v in good) == official["within_service_loss"])
    pairs = [(v[price, "facts"], v[price, "procedure"]) for _, v in runs
             if all(v[price, arm]["bill"] is not None for arm in d.ARMS)]
    classes = Counter()
    for f, p in pairs:
        old, new = f["bill"], p["bill"]
        if new > old:
            # Even optimal subsequent routing cannot beat the facts bill in this branch.
            classes["locked_in" if p["floor"] > old else "avoidable_at_dispatch"] += 1
        elif new < old:
            classes["cheaper"] += 1
        else:
            classes["tie"] += 1
    require(len(pairs) == paired["joint"])
    require(classes["locked_in"] + classes["avoidable_at_dispatch"] == paired["more"])
    require((classes["cheaper"], classes["tie"]) == (paired["less"], paired["equal"]))
    require(sum(p["bill"]-f["bill"] for f, p in pairs) == paired["cost_change"])
    require(sum(p["service"]-f["service"] for f, p in pairs) == paired["service_change"])
    require(sum(p["dispatch"]-f["dispatch"] for f, p in pairs) == paired["dispatch_change"])
    return dict(joint=len(pairs), locked_in=classes["locked_in"],
                avoidable_at_dispatch=classes["avoidable_at_dispatch"],
                tie=classes["tie"], cheaper=classes["cheaper"],
                final_choice_loss={arm: dict(nonoptimal=sum(v["dispatch"] > 0 for v in rows),
                                             units=sum(v["dispatch"] for v in rows))
                                   for arm, rows in zip(d.ARMS, zip(*pairs, strict=True) if pairs else ((), ()), strict=True)})


def check(plan, report, stats):
    require(stats["study"] == report["study"] == d.STUDY)
    groups = linked_data(plan, report)
    result = {}
    for label, runs in groups.items():
        require(sum(p for p, _ in runs) == stats["practice"][label]["both_cheaper"])
        choices = patterns(runs, label)
        bills = {key: economic_checks(runs, key, stats["cells"][key][label]) for key in PRICES}
        result[label] = dict(choices=choices, bills=bills)
    return dict(study=d.STUDY, secondary=True, by_practice=result)
