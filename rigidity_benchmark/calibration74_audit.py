"""Cheap decision rules applied to generated instances. No responses are read."""
from collections import Counter
from itertools import permutations, product

from . import calibration74_design as new
from . import structure72_design as old
from .structure72_request import execute
from .schedule_offers import require


def audit(domain, spec, optimum):
    fees = {(u, v): c for u, v, c in spec[new.FIELDS[domain]]}
    costs = old.feasible(domain, spec)
    pool = product(*spec["layers"]) if domain == "route" else permutations(spec["jobs"])
    for p in pool:
        result = execute(domain, spec, {"order": list(p)}, "completed")
        require(result["delivered"] == ("".join(p) in costs))
        if result["delivered"]:
            require(result["cost"] == costs["".join(p)])
    require(costs[optimum] == 22 == min(costs.values()))
    if domain == "schedule":
        scores = {"".join(p): sum(fees.get(k, 999) for k in old.units(domain, p))
                  for p in permutations(spec["jobs"])}
        other = min(cost for plan, cost in scores.items() if plan != optimum)
        return Counter(n=1, relaxed_minimum=int(other >= 22), relaxed_unique=int(other > 22))
    path = "S"
    for _ in range(5):
        options = [(v, f) for (u, v), f in fees.items() if u == path[-1]]
        if not options:
            break
        path += min(options, key=lambda x: x[1])[0]
    local = all(fees[e] == min(c for (u, v), c in fees.items() if u == e[0])
                for e in old.units(domain, optimum))
    return Counter(n=1, greedy_optimal=int(path == "S"+optimum+"T"), local_minimum=int(local))


def run():
    for domain in new.FIELDS:
        baseline = old.build("g35-"+domain)
        for width in (2, 8, 16):
            tally = Counter()
            for group in baseline["groups"]:
                spec = old.job(group, item=dict(width=width, changed=True))
                tally.update(audit(domain, spec, old.anchors(group)[1]))
            print("v72", domain, width, dict(tally))
        plan = new.build("g35-"+domain)
        print("v74", domain, new.qualify(plan))
        for level in new.LEVELS:
            for changed in (False, True):
                tally = Counter()
                for group in plan["groups"]:
                    spec = old.job(group, item=dict(width=level, changed=changed))
                    tally.update(audit(domain, spec, old.anchors(group)[int(changed)]))
                print("v74", domain, level, "changed" if changed else "original", dict(tally))


if __name__ == "__main__":
    run()
