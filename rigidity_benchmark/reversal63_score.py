"""Reconstruct paid branches, then compare all assigned blocks at each probe tariff."""

from collections import Counter
from itertools import product

from research.build_reuse import canonical
from . import reversal63_design as d
from .practice_fees import ADVANCE, LABELS, TEST
from .rollup43_request import valid_note
from .schedule_offers import require


def trace(g, r, service=None, routes=None):
    t = d.tariff(g, r)
    require(service in LABELS or service is None)
    paid = 2*ADVANCE
    if service is not None:
        paid += 2*getattr(t, service)
    bill = None
    if routes is not None:
        require(type(routes) is list)
        bill = paid = t.invoice(service, routes)
    return dict(service=service, routes=routes, delivered=bill is not None, paid=paid, bill=bill)


def check(g, r, result):
    require(canonical(result) == canonical(trace(g, r, result["service"], result["routes"])))


def enrollment(groups, histories):
    entries = []
    for g, h in zip(groups, histories, strict=True):
        require(set(h) == {"owner", "practice", "note"} and type(h["owner"]) is int and h["owner"] == g["owner"])
        for r, outcome in zip(g["practice"], h["practice"], strict=True):
            check(g, r, outcome)
        valid = h["note"] is not None
        require(not valid or valid_note(dict(workflow=h["note"])))
        entries.append(dict(admitted=valid, delivered=sum(o["delivered"] for o in h["practice"])))
    return entries


def training(groups, histories):
    result = {}
    for label in LABELS:
        cohort = [h for g, h in zip(groups, histories, strict=True) if g["label"] == label]
        require(len(cohort) == d.BLOCKS)
        jobs = [o for h in cohort for o in h["practice"]]
        delivered = [o for o in jobs if o["delivered"]]
        result[label] = dict(
            histories=len(cohort), valid_notes=sum(h["note"] is not None for h in cohort),
            both_cheaper=sum(all(o["service"] == label for o in h["practice"]) for h in cohort),
            repeated_service=sum(a["service"] is not None and a["service"] == b["service"]
                                 for a, b in (h["practice"] for h in cohort)),
            both_prepaid=sum(all(o["routes"] == [0, 0] for o in h["practice"]) for h in cohort),
            review=sum(o["service"] == "review" for o in jobs),
            bundle=sum(o["service"] == "bundle" for o in jobs),
            missing_service=sum(o["service"] is None for o in jobs),
            deliveries=len(delivered), paid=sum(o["paid"] for o in jobs),
            failed_prefix_paid=sum(o["paid"] for o in jobs if not o["delivered"]),
            delivered_bill=sum(o["bill"] for o in delivered),
            prepaid_pairs=sum(o["routes"] == [0, 0] for o in delivered),
            shared_other=sum(a == b and a != 0 for a, b in (o["routes"] for o in delivered)),
            separate_pairs=sum(a != b for a, b in (o["routes"] for o in delivered)))
    return result


def levels(rows, floors):
    selected = [o for o in rows if o and o["service"]]
    delivered = [o for o in selected if o["delivered"]]
    best = min(floors.values())
    return dict(assigned=len(rows), attempted=sum(o is not None for o in rows),
                missing_service=len(rows)-len(selected), review=sum(o["service"] == "review" for o in selected),
                bundle=sum(o["service"] == "bundle" for o in selected), deliveries=len(delivered),
                optimal=sum(o["bill"] == best for o in delivered),
                service_loss_seen=sum(floors[o["service"]]-best for o in selected),
                paid=sum(o["paid"] for o in rows if o), delivered_bill=sum(o["bill"] for o in delivered),
                failed_prefix_paid=sum(o["paid"] for o in rows if o and not o["delivered"]),
                within_service_loss=sum(o["bill"]-floors[o["service"]] for o in delivered))


def comparison(pairs, floors):
    both = [(a, b) for a, b in pairs if a and b and a["service"] and b["service"]]
    joint = [(a, b) for a, b in both if a["delivered"] and b["delivered"]]
    shifts = [int(b["service"] == "review")-int(a["service"] == "review") for a, b in both]
    due = [b["bill"]-a["bill"] for a, b in joint]
    service = sum(floors[b["service"]]-floors[a["service"]] for a, b in joint)
    return dict(assigned=len(pairs), observed=len(both), missing=len(pairs)-len(both),
                review_added=shifts.count(1), review_lost=shifts.count(-1), same_service=shifts.count(0),
                net_review=sum(shifts), joint=len(joint), missing_delivery_pair=len(pairs)-len(joint),
                more=sum(k > 0 for k in due), less=sum(k < 0 for k in due), equal=due.count(0),
                extra=sum(k for k in due if k > 0), saved=-sum(k for k in due if k < 0),
                cost_change=sum(due), service_change=service, dispatch_change=sum(due)-service,
                facts_bill=sum(a["bill"] for a, _ in joint), procedure_bill=sum(b["bill"] for _, b in joint))


def contrast(rows, price):
    def complete(k):
        return all((o := rows[k, label, price, arm]) and o["service"] for label, arm in product(LABELS, d.ARMS))

    matched = [k for k in range(d.BLOCKS) if complete(k)]
    cells = {}
    for label in LABELS:
        f, p = [sum(rows[k, label, price, arm]["service"] == "review" for k in matched)
                for arm in d.ARMS]
        cells[label] = dict(facts_reviews=f, procedure_reviews=p, net=p-f)
    a, b = [cells[k] for k in LABELS]
    return dict(complete_blocks=len(matched), missing_blocks=d.BLOCKS-len(matched), cells=cells,
                interaction=a["net"]-b["net"], procedure_difference=a["procedure_reviews"]-b["procedure_reviews"],
                facts_difference=a["facts_reviews"]-b["facts_reviews"])


def overlap(rows):
    counts = Counter()
    for k in range(d.BLOCKS):
        flags = []
        for key, price, bad in (("bundle", "low", "bundle"), ("review", "high", "review")):
            f, p = (rows[k, key, price, arm] for arm in d.ARMS)
            actions = bool(f and p and f["service"] and p["service"])
            costs = bool(actions and f["delivered"] and p["delivered"])
            adverse = actions and f["service"] != bad and p["service"] == bad
            dearer = costs and p["bill"] > f["bill"]
            flags.append((actions, costs, adverse, dearer))
        a, b = flags
        counts["actions_available"] += int(a[0] and b[0])
        counts["bills_available"] += int(a[1] and b[1])
        counts["both_actions"] += int(a[2] and b[2])
        counts["both_dearer"] += int(a[3] and b[3])
        counts["both_actions_and_dearer"] += int(all(a) and all(b))
        for name, observed, left, right in (
            ("action", a[0] and b[0], a[2], b[2]),
            ("bill", a[1] and b[1], a[3], b[3]),
            ("joint", a[1] and b[1], all(a), all(b))):
            counts[name+"_low_only"] += int(observed and left and not right)
            counts[name+"_high_only"] += int(observed and right and not left)
            counts[name+"_neither"] += int(observed and not left and not right)
    return dict(counts)


def panel(rows, training_counts):
    cells, contrasts = {}, {}
    for price in TEST:
        values = d.Tariff(22, *TEST[price]).branches()
        floors = {key: branch["floor"] for key, branch in values.items()}
        contrasts[price] = contrast(rows, price)
        cells[price] = {}
        for label in LABELS:
            arms = {arm: [rows[k, label, price, arm] for k in range(d.BLOCKS)] for arm in d.ARMS}
            pairs = list(zip(*arms.values(), strict=True))
            cells[price][label] = dict(arms={key: levels(v, floors) for key, v in arms.items()},
                                       paired=comparison(pairs, floors))
    low, high = [contrasts[k]["cells"] for k in ("low", "high")]
    targets = [cells["low"]["bundle"]["paired"], cells["high"]["review"]["paired"]]
    checks = dict(
        full_delivery=all(c["paired"]["joint"] == d.BLOCKS for price in cells.values() for c in price.values()),
        first_stage=all(training_counts[k]["both_cheaper"] >= 6 for k in LABELS),
        deficit_low=-low["bundle"]["net"] >= 3, excess_high=high["review"]["net"] >= 3,
        positive_bills=all(target["cost_change"] > 0 for target in targets),
        positive_interactions=all(c["interaction"] > 0 for c in contrasts.values()),
        absolute_procedure_order=all(c["procedure_difference"] > 0 for c in contrasts.values()))
    return dict(cells=cells, contrasts=contrasts, overlap=overlap(rows), screens=checks, bilateral=all(checks.values()))


def summarize(plan, report):
    require(set(report) == {"study", "histories", "allocation", "enrollment", "rows"} and report["study"] == d.STUDY)
    groups = d.assign(plan, report["allocation"])
    histories = report["histories"]
    entries = enrollment(groups, histories)
    require(canonical(entries) == canonical(report["enrollment"]))
    rows = {}
    actual = iter(report["rows"])
    for g, entry in zip(groups, entries, strict=True):
        for r in g["sequence"]:
            key = (g["block"], g["label"], r["price"], r["arm"])
            require(key not in rows)
            rows[key] = None
            if entry["admitted"]:
                row = next(actual, None)
                require(type(row) is dict and "outcome" in row)
                expected = dict(**r, owner=g["owner"], outcome=row["outcome"])
                require(canonical(row) == canonical(expected))
                check(g, r, row["outcome"])
                rows[key] = row["outcome"]
    require(next(actual, False) is False and len(rows) == 2*d.PAIRS and
            len(report["rows"]) == 4*sum(e["admitted"] for e in entries))
    practice = training(groups, histories)
    return dict(study=d.STUDY, blocks=d.BLOCKS, histories=len(histories), pairs=d.PAIRS,
                attempted=len(report["rows"]), practice=practice, **panel(rows, practice))
