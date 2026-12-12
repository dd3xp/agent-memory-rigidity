"""Reproduce the new replication and an explicitly exploratory twelve-history series."""

from argparse import ArgumentParser
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean

from . import count_analysis as base
from .count_disclosure import DEFAULT_STUDY, CountStudy
from .count_replication import SPEC
from .environment import ARMS, OPENNESS, WORLD_STATES
from .runner import load, save

ANALYSIS_SEED = 2026121224
RESAMPLES = 10000


def uncertainty(values):
    eligible = [v for v in values if v is not None]
    n = len(eligible)
    draws = []
    if n > 1:
        rng = Random(ANALYSIS_SEED)
        draws = sorted(sum(eligible[rng.randrange(n)] for _ in range(n)) / n for _ in range(RESAMPLES))
    interval = [draws[int(len(draws) * p)] for p in (.025, .975)] if draws else None
    return {"histories": n, "mean": mean(eligible) if eligible else None,
            "bootstrap_resamples": len(draws), "analysis_seed": ANALYSIS_SEED,
            "history_percentiles_95": interval, "negative": sum(v < 0 for v in eligible),
            "positive": sum(v > 0 for v in eligible), "ties": eligible.count(0)}


def complete_mean(values):
    return None if any(v is None for v in values) else mean(values)


def history_endpoints(primary):
    rows = []
    for entry in primary["by_history"]:
        rows.append(entry | {
            "mean_interaction_all_routes": complete_mean([entry[f"interaction_{k}"] for k in OPENNESS]),
            "mean_interaction_open_routes": complete_mean([entry[f"interaction_{k}"] for k in OPENNESS if k > 1]),
        })
    estimates = {field: uncertainty([r[field] for r in rows]) for field in rows[0] if field != "cohort"}
    return primary | {"by_history": rows, "estimates": estimates}


def leave_one_out(endpoints):
    rows = endpoints["by_history"]
    return [
        {"omitted_history": omit["cohort"],
         "estimates": {key: {"histories": sum(r[key] is not None for r in rows if r is not omit),
                             "mean": base.average([r[key] for r in rows if r is not omit and r[key] is not None])}
                       for key in rows[0] if key != "cohort"}}
        for omit in rows
    ]


def read_source(folder, spec, batch):
    report, plan = load(folder / "result.json"), load(folder / "count-plan.json")
    if report["mode"] != "model" or report["count_plan_sha256"] != base.digest(folder / "count-plan.json"):
        raise ValueError("Use the original model result and matching published plan")
    data = base.records(report, plan, spec=spec)
    source_sha = base.digest(folder / "result.json")
    for item, source in zip(data, report["episodes"], strict=True):
        trail = source["result"]["trace"]
        item.update(batch=batch, source_cohort=item["cohort"], source_result_sha256=source_sha,
                    actions=len(trail), queries=sum(s["status"] == "catalog_inspected" for s in trail),
                    invalid_actions=sum(s["status"] == "rejected" for s in trail))
    return report, data


def derive(data, spec):
    summary, memory, disclosure = base.derive(data, spec=spec, estimate=uncertainty)
    episodes = {(r["cohort"], r["first_slot"]): r for r in data}
    for pair in memory + disclosure:
        left = episodes[pair["cohort"], pair["from_slot"]]
        right = episodes[pair["cohort"], pair["to_slot"]]
        for field in ("actions", "queries", "invalid_actions"):
            pair[field] = right[field] - left[field] if pair["observed_pair"] else None
    def effort(pairs):
        good = [p for p in pairs if p["joint_exact"]]
        return {"jointly_exact": len(good), **{field: base.average([p[field] for p in good])
                for field in ("actions", "queries", "invalid_actions")}}
    summary["paired_actions"] = {
        "workflow_minus_facts": {cue: effort([p for p in memory if p["visibility"] == cue])
                                 for cue in base.VISIBILITY},
        "count_minus_hidden": {arm: effort([p for p in disclosure if p["arm"] == arm]) for arm in ARMS},
    }
    summary["primary"] = history_endpoints(summary["primary"])
    summary["interval"] = "10000 pre-seeded resamples of whole paired histories. Descriptive only."
    summary["analysis_seed"] = ANALYSIS_SEED
    summary["leave_one_history_out"] = {"early_attempt": leave_one_out(summary["primary"])}
    summary["leave_one_history_out"].update({key: leave_one_out(value) for key, value in summary["secondary"].items()})
    for condition, result in summary["conditions"].items():
        cue, arm = condition.split("/")
        sub = [r for r in data if (r["visibility"], r["arm"]) == (cue, arm)]
        result.update(actions=sum(r["actions"] for r in sub), queries=sum(r["queries"] for r in sub),
                      invalid_actions=sum(r["invalid_actions"] for r in sub))
    return summary, memory, disclosure


def write(folder, data, summary, memory, disclosure):
    folder.mkdir(parents=True, exist_ok=False)
    save(folder / "count-analysis.json", summary)
    for name, rows in (("episodes", data), ("memory-pairs", memory), ("disclosure-pairs", disclosure),
                       ("history-contrasts", summary["primary"]["by_history"])):
        base.write_csv(folder / (name + ".csv"), rows)


def export(source, output, *, earlier=None):
    report, data = read_source(source, SPEC, "replication-8")
    summary, memory, disclosure = derive(data, SPEC)
    summary.update(source_result_sha256=base.digest(source / "result.json"), role="independent replication",
                   new_histories=SPEC.cohorts)
    combined = None
    if earlier is not None:
        before, prior = read_source(earlier, DEFAULT_STUDY, "pilot-4")
        old_histories = {r["facts_sha256"] for r in prior}
        fresh_histories = {r["facts_sha256"] for r in data}
        if len(old_histories) != 4 or len(fresh_histories) != 8 or old_histories & fresh_histories:
            raise ValueError("The exploratory synthesis repeats a factual history")
        prior_releases = set(load(earlier / "count-plan.json")["release_digests"])
        new_releases = set(load(source / "count-plan.json")["release_digests"])
        if prior_releases & new_releases:
            raise ValueError("The replication shares physical releases with the pilot")
        full = prior + [r | {"cohort": r["cohort"] + 4} for r in data]
        spec = CountStudy("release-v2-count-series-exploratory", ANALYSIS_SEED, 12)
        total, pairs, displays = derive(full, spec)
        total.update(role="exploratory synthesis including the pilot",
                     batches={"pilot-4": {"histories": 4, "source_sha256": base.digest(earlier / "result.json")},
                              "replication-8": {"histories": 8, "source_sha256": base.digest(source / "result.json")}},
                     independent_histories=12)
        combined = (full, total, pairs, displays)
    write(output, data, summary, memory, disclosure)
    if combined is not None:
        write(output / "series", *combined)
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--earlier", type=Path)
    args = parser.parse_args()
    answer = export(args.source, args.output, earlier=args.earlier)
    print(answer["primary"]["estimates"]["eight_minus_two"])
