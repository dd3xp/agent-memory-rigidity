"""Descriptive joins after the literal-coverage lock. Outputs stay with the custodian."""
from collections import Counter
from fractions import Fraction
from pathlib import Path
import runpy

from research.build_reuse import canonical
from rigidity_benchmark import crossed48_aggregate, crossed48_score
from rigidity_benchmark import openness47_aggregate, openness47_score


custodian = runpy.run_path(str(Path(__file__).with_name("custodian.py")))


def event(note, fact):
    together = note["delivered"] and fact["delivered"]
    gap = note["price"] - fact["price"] if together else 0
    return Counter(
        opportunities=1, joint=int(together), note_failed=int(not note["delivered"]),
        fact_failed=int(not fact["delivered"]), old_delivery=int(note["old"] and note["delivered"]),
        aligned=int(together and note["old"] and fact["old"]),
        costly=int(note["old"] and gap > 0), reverse=int(fact["old"] and gap < 0),
        joint_price_gap=gap,
    )


def _two_rates(left, right, endpoint):
    """Compare at the history level. Delete one whole history, including all its widths."""
    def rate(items):
        return Fraction(sum(x[endpoint] for x in items), sum(x["opportunities"] for x in items))

    def totals(items):
        return dict(sum_counters(items))

    bounds = None
    if min(len(left), len(right)) > 1:
        differences = [rate(left[:j] + left[j+1:]) - rate(right) for j in range(len(left))]
        differences += [rate(left) - rate(right[:j] + right[j+1:]) for j in range(len(right))]
        bounds = [str(min(differences)), str(max(differences))]
    return dict(complete=totals(left), remaining=totals(right),
                difference=str(rate(left) - rate(right)), leave_one_history=bounds)


def sum_counters(items):
    # Counter addition drops negative entries, including signed price differences.
    total = Counter()
    for item in items:
        total.update(item)
    return total


def single_writer(features, pairs):
    full = [k == 7 for k in features]
    if all(full) or not any(full):
        return {"status": "no variation"}
    table = {}
    for changed, label, endpoint in ((True, "repriced", "costly"), (False, "stable", "aligned")):
        table[label] = {}
        for widths in ((2,), (8,), (16,), (2, 8, 16)):
            blocks = [sum_counters(pairs[i, w, changed] for w in widths) for i in range(len(full))]
            if any(x["opportunities"] != len(widths) for x in blocks):
                raise ValueError("Lost evaluations")
            arms = [[row for row, flag in zip(blocks, full, strict=True) if flag == level]
                    for level in (True, False)]
            table[label][str(widths[0]) if len(widths) == 1 else "all"] = _two_rates(*arms, endpoint)
    return table


def crossed(features, groups):
    if len(features) != 20:
        raise ValueError("Expected two notes for each of ten histories")
    ranks = [(a > b) - (a < b) for a, b in zip(features[::2], features[1::2], strict=True)]
    if not any(ranks):
        return {"status": "no variation"}
    paired = {}
    for group in groups:
        i = group["owner"] - 1
        key = i, group["width"], group["changed"]
        if key in paired or group["sham"] or len(group["jobs"]) != 2:
            raise ValueError("Unexpected matched-history cell")
        sides = [Counter(), Counter()]
        facts_failed = 0
        for job in group["jobs"]:
            fact, = job["facts"]
            facts_failed += int(not fact["delivered"])
            for side, arm in zip(sides, ("left", "right"), strict=True):
                if len(job[arm]) != 2:
                    raise ValueError("Incomplete duplicate exposure")
                for note in job[arm]:
                    side.update(event(note, fact))
        paired[key] = (*sides, facts_failed)
    if len(paired) != 40:
        raise ValueError("Incomplete panel")
    table = {}
    for changed, label, endpoint in ((True, "repriced", "costly"), (False, "stable", "aligned")):
        table[label] = {}
        for widths in ((8,), (16,), (8, 16)):
            total, delta, failures = Counter(), [0] * len(ranks), 0
            for i, rank in enumerate(ranks):
                for w in widths:
                    left, right, missing = paired[i, w, changed]
                    total.update(left)
                    total.update(right)
                    failures += missing
                    delta[i] += rank * (left[endpoint] - right[endpoint])
            scoped = str(widths[0]) if len(widths) == 1 else "all"
            total["failed_peer_comparisons"] = total.pop("fact_failed")
            table[label][scoped] = dict(
                all_comparisons=dict(total), fact_jobs=20 * len(widths), facts_failed=failures,
                ranked=sum(x != 0 for x in ranks), positive=sum(d > 0 for d in delta),
                tied=delta.count(0), negative=sum(d < 0 for d in delta),
                numerator=sum(delta), denominator=40 * len(widths),
                omit_range=[sum(delta) - max(delta), sum(delta) - min(delta)],
                omit_denominator=36 * len(widths))
    return table


def compare(inputs, snapshot, report, counts):
    plan, histories, _, _, allocation = inputs
    if (canonical(histories) != canonical(report["histories"]) or report.get("allocation") != allocation
            or custodian["freeze_features"](*inputs) != snapshot):
        raise ValueError("Exposure or coverage lock drift")
    rows, _ = custodian["_extract"](*inputs)
    features = [row["correct"] for row in rows]
    if plan["study"] == custodian["V48"]:
        if crossed48_aggregate.aggregate(plan, report) != counts:
            raise ValueError("Failed to reproduce v48")
        return crossed(features, crossed48_score.summarize(plan, report)["groups"])
    if openness47_aggregate.aggregate(plan, report) != counts:
        raise ValueError("Failed to reproduce v47")
    comparisons = openness47_score.summarize(plan, report)["comparisons"]
    ordered = (g["owner"] - 1 for turn in openness47_score.rounds(plan, report["enrollment"])
               for g, _ in turn)
    pairs = {}
    for i, item in zip(ordered, comparisons, strict=True):
        key = i, item["width"], item["changed"]
        if key in pairs:
            raise ValueError("Duplicate pair")
        result = item["outcomes"]
        pairs[key] = event(result["procedure"], result["facts"])
    return single_writer(features, pairs)
