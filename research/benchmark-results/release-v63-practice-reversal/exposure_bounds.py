"""Explore fixed display counts in complete v63 service-choice aggregates.

This is finite bookkeeping, not a retriever, an estimator or a confidence
interval. It uses the best bill still attainable just after choosing a service.
"""

import json
from pathlib import Path


STUDY = "release-v63-practice-reversal"
# For each probe in the order (congruent, conflict), 1 means the service
# favored in practice. Each wrong service raises the best bill by four.
ACTIONS = {"adaptive": (1, 0), "both_assigned": (1, 1),
           "both_other": (0, 0), "inverted": (0, 1)}


def change(before, after):
    left, right = ACTIONS[before], ACTIONS[after]
    return 4 * (left[0] - right[0]), 4 * (right[1] - left[1])


def extremes(differences):
    """Exact min and max for each number k of displayed workflows per probe."""
    def sums(xs):
        values = sorted(xs)
        return [(sum(values[:k]), sum(values[len(values)-k:])) for k in range(len(values)+1)]
    differences = list(differences)
    joint = sums(u + v for u, v in differences)
    same = sums(u for u, _ in differences)
    opposite = sums(v for _, v in differences)
    result = []
    for k, (together, a, b) in enumerate(zip(joint, same, opposite, strict=True)):
        result.append(dict(k=k, shared=list(together), separate=[a[0] + b[0], a[1] + b[1]]))
    return result


def bounds(choices):
    matrix = choices["transitions"]
    if set(matrix) != set(ACTIONS) or any(set(row) != set(ACTIONS) for row in matrix.values()):
        raise ValueError("Expected all four joint service patterns")
    differences = []
    for before, row in matrix.items():
        for after, n in row.items():
            if type(n) is not int or not 0 <= n <= 8:
                raise ValueError("Invalid history count")
            differences.extend([change(before, after)] * n)
    if len(differences) != 8 or choices["observed_services"] != 8:
        raise ValueError("Do not extrapolate a missing service")
    for name in ACTIONS:
        if choices["arms"]["facts"][name] != sum(matrix[name].values()):
            raise ValueError("Facts row disagrees")
        if choices["arms"]["procedure"][name] != sum(row[name] for row in matrix.values()):
            raise ValueError("Procedure column disagrees")
    return extremes(differences)


def project(linked, totals):
    if linked["study"] != STUDY or totals["study"] != STUDY:
        raise ValueError("Expected v63")
    result = {}
    for label in ("review", "bundle"):
        group = linked["by_practice"][label]
        series = bounds(group["choices"])
        for price in ("low", "high"):
            if group["bills"][price]["joint"] != 8:
                raise ValueError("Do not impute a missing bill")
        measured = sum(totals["cells"][price][label]["paired"]["service_change"]
                       for price in ("low", "high"))
        if series[-1]["shared"] != [measured, measured]:
            raise ValueError("Full display does not reconstruct service cost")
        result[label] = series
    return dict(study=STUDY, unit="service floor difference from facts in 16 jobs",
                descriptive_only=True, by_practice=result)


if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    args = [json.loads((here / f).read_bytes()) for f in ("linked-choices.json", "aggregates.json")]
    print(json.dumps(project(*args), indent=2, sort_keys=True))
