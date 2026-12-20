"""Registered v20 comparison. One randomized pair per frozen final decision."""
from collections import Counter
from math import comb
from .acquisition_design import ARMS, check_plan


def contrast(differences):
    if len(differences) != 16 or any(type(x) is not int or abs(x) > 1 for x in differences):
        raise ValueError("Exactly sixteen matched binary differences are required")
    counts = Counter(differences)
    n = counts[1] + counts[-1]
    distance = sum(differences)
    extreme = sum(comb(n, k) for k in range(n + 1) if abs(2*k - n) >= abs(distance))
    p = extreme / (1 << n)
    return dict(n=16, gains=counts[1], losses=counts[-1], ties=counts[0], net_both_minus_legacy=distance,
                two_sided_p=p, supports_improvement=bool(distance > 0 and p <= .05))


def score(layout, deliveries):
    """Use verified publications only. Enrollment and v19 results are never inputs."""
    check_plan(layout)
    expected = {entry["slot"] for entry in layout["schedule"]}
    if set(deliveries) != expected or any(type(v) is not bool for v in deliveries.values()):
        raise ValueError("Missing, extra, or non-binary delivery")
    outcomes = {}
    for item in layout["schedule"]:
        key = item["owner"], item["episode"]
        outcomes.setdefault(key, {})[item["arm"]] = int(deliveries[item["slot"]])
    registered = contrast([d["both"]-d["legacy"] for d in outcomes.values()])
    totals = {arm: sum(d[arm] for d in outcomes.values()) for arm in ARMS}
    return dict(registered=registered, delivered=totals)
