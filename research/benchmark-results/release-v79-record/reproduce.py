"""Reproduce v79's coverage, seven gates and history-level intervals from public aggregates."""
from collections import Counter
import json
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent
ARMS = ("facts", "self")


def check(condition, label):
    if not condition:
        raise ValueError(f"Inconsistent v79 data: {label}")


def tally(histogram, optimum):
    """Two timetable pairs per history. Each two-letter code is facts then self."""
    check(sum(histogram.values()) == 64, "history count")
    joint = Counter()
    totals = Counter()
    harm = "AB" if optimum == "A" else "BA"
    saving = harm[::-1]
    for pattern, n in histogram.items():
        pairs = pattern.split()
        check(len(pairs) == 2 and type(n) is int and n > 0, "histogram")
        for pair in pairs:
            check(len(pair) == 2 and set(pair) <= set("ABRNU"), "outcome")
            joint[pair] += n
        totals[pairs.count(harm) - pairs.count(saving)] += n

    arms = {}
    for i, arm in enumerate(ARMS):
        c = Counter()
        for pair, n in joint.items():
            c[pair[i]] += n
        arms[arm] = dict(delivered=c["A"] + c["B"], optimal=c[optimum], old=c["A"],
                         alternative=c["B"], rejected=c["R"] + c["N"], unknown=c["U"])

    def bounds(field):
        delta = arms["self"][field] - arms["facts"][field]
        return [delta - arms["facts"]["unknown"], delta + arms["self"]["unknown"]]

    both = sum(joint[pair] for pair in ("AA", "AB", "BA", "BB"))
    net = joint[harm] - joint[saving]
    missing = 128 - both
    return dict(assigned=128, joint=both, arms=arms, harm=joint[harm], saving=joint[saving],
                delivery_gap_bounds=bounds("delivered"), old_gap_bounds=bounds("old"),
                joint_net_pairs=net, joint_fee_difference=12 * net,
                net_pair_sensitivity=[net - missing, net + missing]), totals


def interval(net):
    # Keep both timetables in the same draw, including histories with zero net change.
    rng = Random("feasibility-v77-offline-paired-percentile")
    draws = sorted(12 * sum(rng.choices(net, k=64)) / 128 for _ in range(20000))
    return dict(estimate=12 * sum(net) / 128, lower=draws[499], upper=draws[19499])


def verify(data, paired):
    screen = data["screen"]
    hist = paired["histogram_by_two_pairs"]
    keep, _ = tally(hist["keep"], "A")
    switch, freq = tally(hist["switch"], "B")
    check(keep == screen["keep"] and switch == screen["switch"], "paired decisions")
    net = paired["net_switches_per_history"]
    check(Counter(net) == freq and all(type(x) is int for x in net), "bootstrap units")
    check(interval(net) == data["fee_interval"], "fee interval")
    money = data["known_charges_and_missing_counts"]
    check(screen["histories"] == 64 and 0 <= screen["workflows"] <= 64, "learning")
    check(100 * screen["practice_deliveries"] == money["practice"]["delivered"], "practice")
    for arm in ARMS:
        bill = 0
        for section, price in ((keep, 112), (switch, 88)):
            a = section["arms"][arm]
            bill += 100 * a["old"] + price * a["alternative"]
        check(bill == money[arm]["delivered"], "delivered costs")

    delivery = all(min(a["delivered"] for a in part["arms"].values()) >= 112
                   and max(map(abs, part["delivery_gap_bounds"])) <= 8 for part in (keep, switch))
    gates = dict(
        practice=screen["practice_deliveries"] >= 112 and screen["workflows"] >= 56,
        delivery=delivery,
        reuse=min(a["optimal"] for a in keep["arms"].values()) >= 96
              and max(map(abs, keep["old_gap_bounds"])) <= 8,
        facts_solve=switch["arms"]["facts"]["optimal"] >= 96,
        paid_loss=switch["joint"] >= 104 and switch["joint_fee_difference"] >= 192
                  and switch["net_pair_sensitivity"][0] > 0,
        old_excess=switch["old_gap_bounds"][0] >= 16,
        specificity=switch["old_gap_bounds"][0] - keep["old_gap_bounds"][1] >= 12,
    )
    check(gates == screen["criteria"] and all(gates.values()) == screen["qualifies"], "gates")
    practices = paired["practice_histogram"]
    n = delivered = usable = matched = 0
    for key, count in practices.items():
        wins, workflow, exact = map(int, key.split(":"))
        check(type(count) is int and count > 0 and wins in (0, 1, 2) and workflow in (0, 1)
              and exact in (0, 1) and exact <= min(wins, workflow), "practice histogram")
        n += count
        delivered += wins * count
        usable += workflow * count
        matched += exact * count
    check(n == 64 and delivered == screen["practice_deliveries"] and
          usable == screen["workflows"], "practice accounting")
    check(dict(exact=matched, assigned=n, passes=matched >= 56) == data["record_coverage"],
          "first line of workflow")
    return all(gates.values()) and matched >= 56


def main():
    summary = json.loads((HERE / "counts.json").read_bytes())
    pairs = json.loads((HERE / "paired.json").read_bytes())
    check(set(summary["domains"]) == set(pairs) == {"route", "schedule"}, "domains")
    diag = json.loads((HERE / "diagnostics.json").read_bytes())
    check(summary["study"] == "record-v79" and summary["calibration"] and
          not summary["formal_launch"], "study")
    decisions = []
    for domain, data in summary["domains"].items():
        decisions.append(verify(data, pairs[domain]))
        failures = diag[domain]["failure_categories"]
        s = data["screen"]
        for arm in ARMS:
            check(sum(failures[arm].values()) == sum(
                s[k]["arms"][arm]["rejected"] for k in ("keep", "switch")), "failed test totals")
        check(sum(failures["practice"].values()) == 128 - s["practice_deliveries"], "practices")
        ledger, calls = data["ledger"], data["attempts"]
        statuses = diag[domain]["physical_http_counts"]
        retries = ledger["retries"]
        check(ledger["terminal"] == ledger["first"] == statuses["200"] == 704 and
              retries + 704 == ledger["physical"] == calls["physical"] == sum(statuses.values())
              <= 768 and statuses.get("503", 0) == retries and 0 <= retries <= 64, "attempts")
        check(0 <= diag[domain]["retried_calls"] <= retries and
              all(t["known"] == 704 and t["unknown"] == retries for t in calls["tokens"].values()),
              "reporting")
        check(calls["tokens"]["reasoning_tokens"]["reported_sum"] <=
              calls["tokens"]["output_tokens"]["reported_sum"], "reasoning")
        check(diag[domain]["reserved"] == {"route": 5046, "schedule": 3576}[domain], "exclusion")
        x = data["screen"]["switch"]
        print(domain, "joint", x["joint"], "harm", x["harm"], "saving", x["saving"],
              "excess", x["joint_fee_difference"], "qualifies", decisions[-1])
    check(all(decisions) == summary["both_qualify"], "joint decision")


if __name__ == "__main__":
    main()
