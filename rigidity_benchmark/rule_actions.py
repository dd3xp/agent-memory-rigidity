"""An offline matched intervention on the concrete arguments of a rule example."""

from collections import Counter
from copy import deepcopy
from functools import lru_cache
import json
from random import Random

from research.build_reuse import canonical
from . import openness47_design as base
from .awm64_memory import StudyRequest, rule_library, successful
from .openness47_score import verify
from .price44_request import NAMES, ORDERS, execute_plan, parse, submit
from .rollup_geometry import PLANS


ENDPOINTS = (base.A, base.B)
ARMS = ("facts", "action_A", "action_B", "header_A", "header_B", "full_A", "full_B")


def _check(ok):
    if not ok:
        raise ValueError("Invalid paired demonstration control")


@lru_cache(maxsize=32)
def _practice_table(owner):
    """Build once per public sheet, without any choices or grades."""
    rng = Random("target-twins-v1/" + str(owner))
    for _ in range(10000):
        a = rng.sample(range(11, 40), 7)
        low, high = a[0]+a[1]+a[5], a[2]+a[3]+a[6]
        if high != low+1 or low//10 != high//10 or high > 99:
            continue
        sums = Counter(sum(v for v, b in zip(a, bits, strict=True) if b == "1")
                       for bits in PLANS)
        if sums[low] == sums[high] == 1:
            break
    else:
        raise ValueError("No matching amount combination")

    def volume_triplet():
        for _ in range(1000):
            i, j = rng.choices(range(11, 23), k=2)
            if 11 <= 44-i-j <= 22:
                return i, j, 44-i-j
        raise ValueError("No matching volume combination")

    i, j, k = volume_triplet()
    p, q, r = volume_triplet()
    return tuple(a), (i, j, p, q, rng.randrange(11, 23), k, r)


def endpoints(group):
    return tuple(base.display(b, group["names"]) for b in ENDPOINTS)


def practice(group, *, reverse_price, larger_a, first_b):
    """Old orders differ only by a unit target. Price orientation is independent."""
    _check(all(type(b) is bool for b in (reverse_price, larger_a, first_b)))
    amounts, volumes = _practice_table(group["owner"])
    if larger_a:
        amounts = tuple(amounts[i] for i in (2, 3, 0, 1, 4, 6, 5))
    old = base.task(group, item=dict(width=2, changed=reverse_price))
    for row in old["streams"]:
        i = group["names"].index(row["stream"])
        row.update(amount=amounts[i], volume=volumes[i])
    goals = [sum(a for a, b in zip(amounts, bits, strict=True) if b == "1")
             for bits in ENDPOINTS]
    jobs = [dict(deepcopy(old), target=t) for t in goals]
    for j, job in enumerate(jobs):
        _check(base.feasible(job) == {endpoints(group)[j]: 22 if j == reverse_price else 34})
    return jobs[::-1] if first_b else jobs


def _mask(full, kind):
    library = deepcopy(full)
    workflow, = library["workflows"]
    if kind == "header":
        workflow["actions"][0].pop("args")
    elif kind == "action":
        workflow["observation"].pop("target")
        workflow["outcome"].pop("cost")
    else:
        _check(kind == "full")
    return library


def materials(group, jobs, results):
    """Only a delivered pair contributes. Never construct a missing successful action."""
    _check(len(jobs) == len(results) == 2)
    _check(abs(jobs[0]["target"] - jobs[1]["target"]) == 1)
    _check(dict(jobs[0], target=jobs[1]["target"]) == jobs[1])
    goals = endpoints(group)
    _check({tuple(base.feasible(job)) for job in jobs} == {(goals[0],), (goals[1],)})
    valid = [verify(result, job)["delivered"] for job, result in zip(jobs, results, strict=True)]
    if not all(valid):
        return None
    episodes, facts = [], []
    for job, result in zip(jobs, results, strict=True):
        args = dict(zip(NAMES, (ORDERS[int(x)] for x in result["plan"]), strict=True))
        entry = dict(job=job, accepted=True, cost=result["cost"])
        episodes.append(dict(entry, choices=args))
        facts.append(dict(entry, totals=result["totals"]))
    traces = successful(episodes)
    cards = {"facts": None}
    for index, result in enumerate(results):
        arm = "AB"[goals.index(result["plan"])]
        full = rule_library(traces, index)
        for kind in ("action", "header", "full"):
            cards[f"{kind}_{arm}"] = _mask(full, kind)
    _check(set(cards) == set(ARMS))
    return facts, cards


def order_requests(model, current, pair):
    """Build synthetic local requests for checking. No transport or deployment path."""
    facts, cards = pair
    requests = {}
    for arm in ARMS:
        slot = f"offline-{ARMS.index(arm)}"
        content = submit(slot, current).content
        content["historical_facts"] = deepcopy(facts)
        if cards[arm] is not None:
            content["saved_experience"] = deepcopy(cards[arm])
        requests[arm] = StudyRequest(slot, model, content)
    return requests


def _unpack(request):
    raw = request.wire_bytes()
    body = json.loads(raw)
    part = body["contents"][0]["parts"][0]
    packet = json.loads(part["text"])
    _check(raw == canonical(body) and canonical(packet).decode() == part["text"])
    return raw, body, packet


def _rewrite(body, packet):
    updated = deepcopy(body)
    updated["contents"][0]["parts"][0]["text"] = canonical(packet).decode()
    return canonical(updated)


def check_orders(group, current, pair, requests):
    """Only six values may vary between the two action-only native requests."""
    facts, cards = pair
    _check(set(requests) == set(cards) == set(ARMS))
    baseline = requests["facts"].wire_bytes()
    bodies = {}
    for arm, request in requests.items():
        raw, body, packet = _unpack(request)
        _check(len(raw) <= 32768 and packet["job"] == current)
        _check(packet["historical_facts"] == facts)
        _check(("saved_experience" in packet) == (arm != "facts"))
        _check(packet.pop("saved_experience", None) == cards[arm])
        _check(_rewrite(body, packet) == baseline)
        bodies[arm] = raw

    for key, bits in zip("AB", endpoints(group), strict=True):
        full = cards["full_"+key]
        workflow, = full["workflows"]
        old = workflow["observation"]
        actual = execute_plan(old, bits, "submitted")
        _check(actual["delivered"] and base.feasible(old) == {bits: actual["cost"]})
        _check(workflow["outcome"] == dict(accepted=True, cost=actual["cost"]))
        _check(facts.count(dict(job=old, accepted=True, cost=actual["cost"], totals=actual["totals"])) == 1)
        _check(parse(workflow["actions"][0]["args"]) == bits)
        for kind in ("header", "action"):
            _check(cards[kind+"_"+key] == _mask(full, kind))

    _, body, packet = _unpack(requests["action_A"])
    source = packet["saved_experience"]["workflows"][0]["actions"][0]["args"]
    target = cards["action_B"]["workflows"][0]["actions"][0]["args"]
    _check(Counter(source.values()) == Counter(target.values()))
    _check(sum(source[name] != target[name] for name in NAMES) == 6)
    source.update(target)
    _check(len(bodies["action_A"]) == len(bodies["action_B"]))
    _check(_rewrite(body, packet) == bodies["action_B"])
    _check(len(bodies["full_A"]) == len(bodies["full_B"]))
    _check(len(bodies["header_A"]) == len(bodies["header_B"]))
