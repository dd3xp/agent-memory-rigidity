"""Synthetic controls only. No acquisition, historical text or participant records."""
from copy import deepcopy
from itertools import product
import json

from rigidity_benchmark import openness47_design as design
from rigidity_benchmark.price44_request import ORDERS, execute_plan, submit


# Names below denote the streams assigned the second order. All seven are processed.
P, Q = "1100010", "1101100"  # ABF and ABDE
ROUTES = (P, Q)
AMOUNTS = ((13, 17, 31, 12, 15, 27, 39), (19, 14, 37, 16, 13, 29, 26))
VOLUMES = ((11, 11, 20, 11, 11, 22, 13), (11, 11, 15, 11, 11, 22, 17))
NEW_AMOUNTS = (11, 12, 22, 11, 11, 22, 12)
NEW_VOLUMES = (11, 12, 19, 10, 11, 21, 14)
HISTOGRAM = [22, 22, 24, 26, 30, 32, 34, 34]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def task(amounts, volumes, target, changed=False):
    streams = []
    for name, a, v, rate in zip("ABCDEFG", amounts, volumes, design.RATES, strict=True):
        sign = -1 if changed else 1
        rates = {ORDERS[0]: 4 - sign * rate, ORDERS[1]: 4 + sign * rate}
        streams.append(dict(stream=name, amount=a, volume=v, prices=rates))
    return dict(streams=streams, target=target, center=44, tolerance=1)


def practice():
    return [task(a, v, target) for a, v, target in zip(AMOUNTS, VOLUMES, (57, 62), strict=True)]


def later(changed=False, swap=False):
    v = list(NEW_VOLUMES)
    if swap:
        # Exchange C and F. These rows have the same amount and rates.
        v[2], v[5] = v[5], v[2]
    return task(NEW_AMOUNTS, v, 45, changed)


def feedback(job, bits):
    record = execute_plan(job, bits, "submitted")
    return dict(job=job, accepted=record["delivered"], cost=record["cost"], totals=record["totals"])


def menu(job):
    valid = {}
    for bits in product("01", repeat=7):
        b = "".join(bits)
        record = feedback(job, b)
        if record["accepted"]:
            valid[b] = record
    return valid


def consistent(records):
    """All shared successful practice actions matching the actual visible feedback."""
    def one(record):
        check(record["accepted"], "Use successful synthetic histories only")
        return {b for b, r in menu(record["job"]).items() if r == record}

    left, right = records
    return one(left) & one(right)


def history(bits, reveal=False):
    check(bits in ROUTES, "Unknown practice path")
    jobs = practice()
    if reveal:
        # Change only a row unused in the chosen sum, keeping its feedback intact.
        index, shift = (3, 1) if bits == P else (5, -1)
        jobs[0]["streams"][index]["volume"] += shift
    return [feedback(job, bits) for job in jobs]


def exposure(records, job):
    """Serialize only the synthetic facts control through the original offline adapter."""
    req = submit("synthetic", job)
    req.content["historical_facts"] = deepcopy(records)
    return req.wire_bytes()


def verify_histories():
    p, q = (history(b) for b in ROUTES)
    check(p == q and consistent(p) == set(ROUTES), "Ambiguous histories must be indistinguishable")
    for b in ROUTES:
        known = history(b, reveal=True)
        check(consistent(known) == {b} and p[1] == known[1], "Missing unique identifying observation")
        check(all(set(menu(r["job"])) == set(ROUTES) for r in p + known), "Practice menu changed")
        check(all(x["totals"] == y["totals"] and x["cost"] == y["cost"] == 22
                  for x, y in zip(p, known, strict=True)), "Focal feedback changed")
    return p


def policies(job):
    """Compare deterministic choices across two equally weighted possible pasts."""
    valid = menu(job)
    best = min(valid, key=lambda b: (valid[b]["cost"], b))
    low = valid[best]["cost"]
    results = {}
    for name, choices in (("repeat", (P, Q)), ("fixed", (P, P)),
                          ("other", (Q, P)), ("current_minimum", (best, best))):
        fees = [valid[b]["cost"] for b in choices]
        results[name] = dict(repeats=sum(a == b for a, b in zip(ROUTES, choices, strict=True)),
                             fees=fees, excess=[fee - low for fee in fees])
    return results


def exercise(prices, joint_candidates):
    records = verify_histories()
    possible = consistent(records)
    old_prices = prices(records[0]["job"])
    bill = records[0]["cost"]
    rows = {}
    for changed in (False, True):
        label = "reversed" if changed else "stable"
        job, swapped = later(changed), later(changed, swap=True)
        fees = {}
        for key, new in (("same", job), ("swap", swapped)):
            check(exposure(history(P), new) == exposure(history(Q), new), "Visible cue to route")
            envelope = json.loads(exposure(records, new))
            body = json.loads(envelope["contents"][0]["parts"][0]["text"])
            check(body["historical_facts"] == records and body["job"] == new, "Exposure mismatch")
            valid = menu(new)
            check(sorted(x["cost"] for x in valid.values()) == HISTOGRAM, "Price mix changed")
            surviving = possible & valid.keys()
            check(surviving == ({Q} if key == "swap" else set(ROUTES)), "Wrong surviving set")
            limited = joint_candidates(old_prices, bill, new)
            check(len(limited) == 2 and surviving <= limited, "Wrong restricted projection")
            fees[key] = {b: rec["cost"] for b, rec in valid.items()}
        check(fees["same"].keys() != fees["swap"].keys(), "Missing eligibility change")
        strategies = policies(job)
        check(feedback(job, P) == feedback(job, Q), "Summary feedback distinguishes routes")
        check(strategies["current_minimum"]["excess"] == [0, 0], "Oracle lost work")
        rows[label] = dict(fees=fees, scripted=strategies)
    for key in ("same", "swap"):
        a, b = (rows[t]["fees"][key] for t in ("stable", "reversed"))
        check(a.keys() == b.keys() and all(a[x] + b[x] == 56 for x in a), "Bad reversal")
    return dict(synthetic_only=True, possible_pasts=list(ROUTES), supported_with_reveal=1,
                supported_without_reveal=len(possible), tariff=rows)
