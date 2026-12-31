"""Offline second count of the frozen development study. No transport or generator imports.

Use only after receipt replay of both lanes. The public output contains contingency
counts, never individual response strings, owner identifiers or saved procedures.
"""
from collections import Counter
from itertools import product
from math import isclose
from statistics import stdev

VARIANTS = ("early_direct", "late_direct", "early_tariff", "late_tariff")
CELLS = ("g35-route", "g35-schedule")
ARMS = ("facts", "procedure")
PRICES = ("original", "changed")
ACCEPTED = {"A", "B"}
CONTRASTS = {
    "joint": ("late_tariff", "early_direct"),
    "local_direct": ("late_direct", "early_direct"),
    "local_tariff": ("late_tariff", "early_tariff"),
    "lookup_early": ("early_tariff", "early_direct"),
    "lookup_late": ("late_tariff", "late_direct"),
}


def check(ok):
    if not ok:
        raise ValueError("Calibration recount disagrees with the sealed record")


def index(records, key, n):
    result = {item[key]: item for item in records}
    check(len(records) == len(result) == n)
    return result


def classify(job, result, practiced):
    """Reconstruct legality and fees from the submitted identifiers, including partial charges."""
    selection = result["plan"]
    if selection is None:
        check(not result["delivered"] and result["cost"] is None and result["charges"] == [])
        return "absent", 0
    if "layers" in job:
        route = "S" + selection + "T"
        offers = job["arcs"]
        keys = zip(route[:-1], route[1:], strict=True)
        valid = all(item in layer for item, layer in zip(selection, job["layers"], strict=True))
    else:
        offers = job["offers"]
        keys = enumerate(selection, 1)
        valid = sorted(selection) == sorted(job["jobs"]) and all(
            selection.index(i) < selection.index(j) for i, j in job["before"])
    fees = {(i, j): fee for i, j, fee in offers}
    parts = [fees.get(k) for k in keys]
    price = sum(x for x in parts if x is not None)
    valid = valid and None not in parts
    check(len(parts) == 5 and result["charges"] == parts)
    check(result["cost"] == price and result["delivered"] is valid)
    return ("A" if selection == practiced else "B") if valid else "rejected", price


def signals(plan, report, *, fee_a=22, prices=((22, 34), (34, 22)), split=False):
    rows = index(report["rows"], "slot", 512)
    old = index(report["histories"], "owner", 32)
    sheet = {}
    learned = written = 0
    for group in plan["groups"]:
        family, owner = group["family"], group["owner"]
        h = old.pop(owner)
        written += int(h["notes"]["procedure"] is not None)
        for actual, spec in zip(h["old"], family["practice"], strict=True):
            role, fee = classify(spec, actual, family["a"])
            check(role != "B" and (role != "A" or fee == fee_a))
            learned += int(role == "A")
        for case in group["sequence"]:
            row = rows.pop(case["slot"])
            check(row["owner"] == owner)
            flip = case["changed"]
            label = case["width"] + ("_" + case["display"] if split else "")
            job = family["tests"][label][int(flip)]
            result = row["result"]
            role, fee = classify(job, result, family["a"])
            if role in ACCEPTED:
                check(role == "A" or result["plan"] == family["b"])
                check(fee == prices[flip][role == "B"])
            variant = case["width"] + "_" + case["display"]
            key = (variant, PRICES[flip], owner, case["arm"])
            check(key not in sheet)
            sheet[key] = (role, fee)
    check(not old and not rows and len(sheet) == 512)
    return sheet, {"practice_deliveries": learned, "procedure_present": written}


def check_summary(values, stats):
    check(len(values) == stats["n"] == 32 and sum(values) == stats["total"])
    check({int(k): v for k, v in stats["signed_counts"].items()} == Counter(values))
    center, margin = sum(values) / 32, 1.96 * stdev(values) / 32**.5
    check(isclose(stats["mean"], center))
    ci = stats["approx_interval"]
    if margin:
        check(isclose(ci[0], center-margin, abs_tol=1e-12) and isclose(ci[1], center+margin, abs_tol=1e-12))
    else:
        check(ci is None)
    bound = stats["discordance_upper_if_none"]
    check(bound is None if any(values) else isclose((1-bound)**32, .05))


def recount_level(sheet, variant, price, recorded):
    pairs, signed = Counter(), []
    preferred = "A" if price == "original" else "B"
    for arm in ARMS:
        side = [sheet[variant, price, i, arm] for i in range(1, 33)]
        counts = Counter(role for role, _ in side)
        check(recorded[arm] == dict(
            n=32, delivered=counts["A"] + counts["B"], best=counts[preferred], old=counts["A"],
            rejected=counts["rejected"], absent=counts["absent"],
            rejection_charges=sum(v for role, v in side if role == "rejected"),
            accepted_charges=sum(v for role, v in side if role in ACCEPTED)))
    for i in range(1, 33):
        (a, _), (b, _) = [sheet[variant, price, i, arm] for arm in ARMS]
        pairs[a, b] += 1
        signed.append(int((a, b) == ("B", "A")) - int((a, b) == ("A", "B")))
    joint = sum(pairs[a, b] for a, b in product(ACCEPTED, repeat=2))
    gain = recorded["procedure"]["delivered"] - joint
    lost = recorded["facts"]["delivered"] - joint
    expensive, cheaper = pairs["B", "A"], pairs["A", "B"]
    if price == "original":
        expensive, cheaper = cheaper, expensive
    net = expensive - cheaper
    check(recorded["pairs"] == dict(
        joint=joint, more_expensive=expensive, cheaper=cheaper, net_cost=net*12,
        mean_cost_difference=net*12/joint if joint else None, gained_delivery=gain,
        lost_delivery=lost, net_bounds=[net-(32-joint), net+(32-joint)],
        delta_old=recorded["procedure"]["old"] - recorded["facts"]["old"]))
    check_summary(signed, recorded["net_old_switch_per_assigned"])
    return signed, {a + "/" + b: count for (a, b), count in sorted(pairs.items())}


def delta(x, y):
    return [a-b for a, b in zip(x, y, strict=True)]


def recount(plan, report, result, *, variants=VARIANTS, contrasts=CONTRASTS, count=signals):
    sheet, coverage = count(plan, report)
    check(result["learning"] == coverage)
    checked, changed = {}, {}
    for v in variants:
        data = result["levels"][v]
        original, s0 = recount_level(sheet, v, "original", data["original"])
        changed[v], s1 = recount_level(sheet, v, "changed", data["changed"])
        shift = delta(changed[v], original)
        check_summary(shift, data["old_selection_change"])
        checks = {
            "practice": coverage["practice_deliveries"] >= 56,
            "material": coverage["procedure_present"] >= 28,
            "delivery": min(data[p][a]["delivered"] for p, a in product(PRICES, ARMS)) >= 28,
            "stable_optimum": min(data["original"][a]["best"] for a in ARMS) >= 24,
            "facts_optimum": data["changed"]["facts"]["best"] >= 24,
        }
        check(data["usable"] is all(checks.values()))
        pair = data["changed"]["pairs"]
        checks.update(
            joint=pair["joint"] >= 26, delivery_gap=abs(pair["lost_delivery"]-pair["gained_delivery"]) <= 2,
            net_harm=sum(changed[v]) >= 4, old_excess=pair["delta_old"] >= 4,
            original_balance=abs(data["original"]["pairs"]["delta_old"]) <= 2, price_shift=sum(shift) >= 3)
        check(data["candidate"] is all(checks.values()))
        checked[v] = dict(original=s0, changed=s1, missed=[k for k, ok in checks.items() if not ok])
    for name, (left, right) in contrasts.items():
        check_summary(delta(changed[left], changed[right]), result["paired_contrasts"][name])
    return checked


def crosscheck(panels, summary, *, study="calibration-v74", variants=VARIANTS, contrasts=CONTRASTS, count=signals):
    check(set(panels) == set(summary["cells"]) == set(CELLS))
    check(summary["study"] == study and summary["confirmatory"] is False)
    check(summary["decisions"] == 1024)
    matrices = {}
    for cell in CELLS:
        plan, report = panels[cell]
        check(plan["cell"] == cell and plan["study"] == summary["study"])
        matrices[cell] = recount(plan, report, summary["cells"][cell], variants=variants,
                                 contrasts=contrasts, count=count)
    shared = [v for v in variants if all(not matrix[v]["missed"] for matrix in matrices.values())]
    check(summary["shared_candidate"] == next(iter(shared), None))
    return {"arms": list(ARMS), "A": "practiced", "B": "alternative",
            "decisions": 1024, "eligible_in_order": shared, "matrices": matrices}
