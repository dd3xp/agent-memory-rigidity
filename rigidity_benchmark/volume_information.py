"""Offline test of which visible fields are necessary to identify a cheapest action."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path

from . import crossed48_design as crossed
from . import openness47_design as wide
from .price44_request import execute_plan

OLD, FIRST, SECOND = wide.A, wide.B, "0001101"
RATES = (-2, -1, 0, 1, 0, -1, 1)
ROOT = Path(__file__).resolve().parents[1] / "research" / "benchmark-results"


def relaxed(job):
    """Ignore all volume information and optimize the amount constraint alone."""
    rows = sorted(job["streams"], key=lambda r: r["stream"])
    by_cost = defaultdict(set)
    for bits in wide.PLANS:
        items = list(zip(rows, bits, strict=True))
        if sum(r["amount"]*int(x) for r, x in items) == job["target"]:
            cost = sum(r["prices"][wide.ORDERS[int(x)]] for r, x in items)
            by_cost[cost].add(bits)
    return by_cost[min(by_cost)]


def optima(choices):
    return {k for k, v in choices.items() if v == min(choices.values())}


def audit(plan):
    v48 = plan["study"] == crossed.STUDY
    (crossed if v48 else wide).allowed_slots(plan)
    result = Counter()
    for group in plan["schedule"]:
        for x in group["sequence"][::5 if v48 else 2]:
            spec = crossed.job(group, x) if v48 else wide.task(group, item=x)
            actual = wide.feasible(spec)
            if len(actual) != x["width"]:
                raise ValueError("Bad public geometry")
            guess = relaxed(spec)
            scope = "multiple" if x["width"] > 1 else "single"
            label = "changed" if x["changed"] else "stable"
            result[scope+"_"+label+"_jobs"] += 1
            result[scope+"_"+label+"_solved"] += int(len(guess) == 1 and guess == optima(actual))
    return dict(result)


def make_job(params, width, changed, mirror, exchange=False):
    """Prototype only. One swap within the old plan widens the feasible set."""
    d, b, c, tolerance = params
    if not (0 < d < b < c <= 12 and c-b <= tolerance < c-b+d and width in (4, 14)):
        raise ValueError("Outside candidate domain")
    v = [b, 0, -d, -b, d, -c, c]
    if width == 14:
        v[0], v[5] = v[5], v[0]
    if mirror:
        v = [-u for u in v]
    if mirror != exchange:
        v[2], v[4] = v[4], v[2]
    streams = []
    for i, name in enumerate("ABCDEFG"):
        r = -RATES[i] if changed else RATES[i]
        streams.append(dict(stream=name, amount=17 if i < 5 else 25, volume=22+v[i],
                            prices=dict(zip(wide.ORDERS, (4-r, 4+r), strict=True))))
    return dict(streams=streams, target=59, center=66, tolerance=tolerance)


def swapped(bits):
    return bits[:2]+bits[4]+bits[3]+bits[2]+bits[5:]


def neighborhood(choices):
    distances = {bits: sum(i != j for i, j in zip(bits, OLD, strict=True))
                 for bits in choices if bits != OLD}
    nearest = min(distances.values())
    costs = [choices[k] for k, d in distances.items() if d == nearest]
    return [nearest, len(costs), choices[OLD]-min(costs)]


def bank():
    """Finite family with price symmetry. Only the numerical tasks determine inclusion."""
    for d, b, c in combinations(range(1, 13), 3):
        for tolerance in range(c-b, c-b+d):
            params = d, b, c, tolerance
            # Each amount solution contains exactly two of the first five and one of the last two.
            small, large = [wide.feasible(make_job(params, w, False, False)) for w in (4, 14)]
            if len(small) != 4 or len(large) != 14 or not small.keys() < large.keys():
                continue
            if all(Counter(s.values()) == Counter(56-x for x in s.values()) for s in (small, large)):
                yield params


def verify(params, exchange=False):
    jobs = {}
    tables = {}
    for width in (4, 14):
        for changed in (False, True):
            for mirror in (False, True):
                job = make_job(params, width, changed, mirror, exchange)
                solution = wide.feasible(job)
                best = SECOND if mirror != exchange else FIRST
                if (len(solution) != width or solution.get(OLD) != (34 if changed else 22)
                        or solution.get(best) != (22 if changed else 34)
                        or optima(solution) != {best if changed else OLD}
                        or relaxed(job) != ({FIRST, SECOND} if changed else {OLD})):
                    raise ValueError("Wrong price or feasible set")
                for bits in wide.PLANS:
                    action = execute_plan(job, bits, "submitted")
                    if ((bits in solution) != action["delivered"]
                            or (bits in solution and solution[bits] != action["cost"])):
                        raise ValueError("Operation engine disagrees")
                jobs[width, changed, mirror] = job
                tables[width, changed, mirror] = solution
    volumes = {tuple(sorted(r["volume"] for r in j["streams"])) for j in jobs.values()}
    if len(volumes) != 1 or len(set(next(iter(volumes)))) != 7:
        raise ValueError("Repeated or unmatched volumes")
    for changed in (False, True):
        for mirror in (False, True):
            small, large = [tables[w, changed, mirror] for w in (4, 14)]
            if not small.items() < large.items():
                raise ValueError("Not nested")
        for w in (4, 14):
            base, other = [tables[w, changed, m] for m in (False, True)]
            if {swapped(k): v for k, v in base.items()} != other:
                raise ValueError("Not isomorphic")
            if Counter(base.values()) != Counter(tables[w, not changed, False].values()):
                raise ValueError("Asymmetric prices")
    for i in range(7):
        entries = [job["streams"][i] for (w, changed, m), job in jobs.items() if changed]
        if i in (2, 4) and any(x != entries[0] for x in entries):
            raise ValueError("Tie rows changed")
    return [neighborhood(tables[w, True, False]) for w in (4, 14)]


def check_cues(params, width):
    """Every price and any one volume still leave both answers equally frequent."""
    buckets = defaultdict(Counter)
    for mirror in (False, True):
        for exchange in (False, True):
            job = make_job(params, width, True, mirror, exchange)
            best, = optima(wide.feasible(job))
            for i, row in enumerate(job["streams"]):
                buckets[i, row["volume"]][best] += 1
    if any(counts[FIRST] != counts[SECOND] for counts in buckets.values()):
        raise ValueError("A single volume predicts a preferred optimum")
    return len(buckets)


def study():
    plans = {}
    for design in (wide, crossed):
        plan = json.loads((ROOT / design.STUDY / "plan.json").read_bytes())
        plans[design.STUDY] = audit(plan)
    family = list(bank())
    profiles = {tuple(tuple(r) for r in verify(p, e)) for p in family for e in (False, True)}
    if len(profiles) != 1:
        raise ValueError("Describe different neighborhoods separately")
    cue_buckets = sum(check_cues(p, w) for p in family for w in (4, 14))
    example = family[0]
    cases = []
    for w in (4, 14):
        for mirror in (False, True):
            job = make_job(example, w, True, mirror)
            choices = wide.feasible(job)
            cases.append(dict(width=w, mirror=mirror, volumes=[r["volume"] for r in job["streams"]],
                              optimum=sorted(optima(choices)), legal_prices=sorted(choices.values())))
    return dict(public_geometry_only=True, model_calls=0, outcomes_used=0, previous=plans,
                parameters=family, layouts=len(family), prototype_jobs=len(family)*16,
                balanced_column_value_checks=cue_buckets,
                action_checks=len(family)*16*len(wide.PLANS), example_parameters=example,
                repriced_examples=cases, nearest_edits_count_max_saving=next(iter(profiles)))


if __name__ == "__main__":
    print(json.dumps(study(), sort_keys=True, indent=2))
