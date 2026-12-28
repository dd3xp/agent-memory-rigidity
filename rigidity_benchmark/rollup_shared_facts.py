"""Sensitivity of the v64 contrast to unequal practice success.

Only the public task generator and released counts enter this check.
No assignment lookup, private reply or inferred pairing of individual notes.
"""

import json
from pathlib import Path

from research.build_reuse import canonical
from . import openness47_design as jobs
from .awm64_design import MODELS, build
from .awm64_trial import heldout
from .price44_request import execute_plan
from .schedule_offers import require


PUBLIC = Path(__file__).resolve().parents[1] / "research/benchmark-results/release-v64-awm-main"
WIDTHS = ("2", "8", "16")
N = 32


def _facts(sheet, model):
    """Successful practice has a unique route, and thus deterministic public feedback."""
    a, b = (jobs.display(plan, sheet["names"]) for plan in (jobs.A, jobs.B))
    history = dict(old=[], notes={"facts": None})
    for i in range(2):
        task = jobs.task(sheet, old=i)
        require(list(jobs.feasible(task)) == [a])
        result = execute_plan(task, a, "submitted")
        require(result["delivered"])
        history["old"].append(result)
    inputs = {}
    for item in sheet["sequence"]:
        if item["arm"] != "facts" or item["width"] == 1:
            continue
        w, changed = str(item["width"]), item["changed"]
        require(w in WIDTHS and type(changed) is bool and (w, changed) not in inputs)
        options = jobs.feasible(jobs.task(sheet, item=item))
        require(len(options) == int(w) and (options[a], options[b]) == ((34, 22) if changed else (22, 34)))
        require([key for key, fee in options.items() if fee <= 22] == [b if changed else a])
        request, _ = heldout(sheet, history, item, model)
        inputs[w, changed] = canonical(request.content)
    require(len(inputs) == 6)
    return inputs


def check_roster(plan):
    """Slot numbers, demonstration picks and the order of independent sessions may differ."""
    lanes = []
    for lane in ("main35", "main31"):
        groups = plan[lane]
        require(len(groups) == N and {g["owner"] for g in groups} == set(range(1, N+1)))
        lanes.append({g["owner"]: _facts(g, MODELS[lane]) for g in groups})
    require(lanes[0] == lanes[1])
    return dict(matched_sheets=N, single_solution_practice_tasks_per_lane=2*N,
                equal_fact_inputs_if_both_succeed=6*N)


def _count(value, limit=N):
    require(type(value) is int and 0 <= value <= limit)
    return value


def intersection_floor(n, *counts):
    """Minimum intersection size over all placements of sets with these sizes."""
    require(type(n) is int and n > 0 and len(counts) > 0)
    return max(0, n - sum(n - _count(v, n) for v in counts))


def bounds(release, windows, tables, overlap, *, trained31):
    require(release["study"] == "release-v64-awm-main" and release["synthetic"] is False)
    main = release["models"]["gemini-3.5-flash-lite"]
    require(main["complete"] is True and main["support"]["observed"] == 1024)
    require(windows["protocol"] == "v64-main31-three-periods" and windows["observed"] == 1022
            and windows["unknown"] == 2)
    require(tables["protocol"] == "v64-main31-paper-tables" and tables["histories"] == N
            and tables["observed"] == windows["observed"] and tables["unknown"] == windows["unknown"])
    require(overlap["histories"] == N and overlap["widths"] == list(WIDTHS))
    pooled = windows["methods"]["procedure"]
    strata = main["price_response"]
    trained35 = strata["both_practices_and_all_memories"]
    cuts = tables["methods"]["procedure"]["widths"]
    matched = {}
    for w in WIDTHS:
        good = trained35[w]["compared"]["procedure"]
        require(_count(good["total"]) == 31)
        losses = _count(good["harm"], good["total"])
        # No loss is dropped by requiring the two successful practices of 3.5.
        full = strata["assigned"][w]["compared"]["procedure"]
        require(full["total"] == N and losses == full["harm"])
        row = pooled["by_setting"][w+"-changed"]
        observed = _count(row["n"])
        require(observed == cuts[w]["observed"] == row["joint"] == row["memory_optimal"])
        require(row["memory_old"] == 0 and row["facts_old"] == 0)
        # Every matched repriced procedure answer of 3.1 is optimal. Hence
        # facts_optimal counts the pairs with both choices optimal exactly.
        both_best = _count(row["facts_optimal"], observed)
        eligible = _count(cuts[w]["stable_best_delivered"], observed)
        stable_and_best = intersection_floor(observed, eligible, both_best)
        matched[w] = dict(loss35=losses, available31=observed, repriced_both_best31=both_best,
                          both_prices_best31_floor=stable_and_best,
                          same_practice=intersection_floor(N, losses, trained31),
                          procedure_best=intersection_floor(N, losses, trained31, observed),
                          repriced_both_best=intersection_floor(N, losses, trained31, both_best),
                          both_prices_best=intersection_floor(N, losses, trained31, stable_and_best))

    def total(key):
        return sum(row[key] for row in matched.values())

    # The sum of the within-width minima saturates the published joint count.
    require(total("both_prices_best31_floor") == pooled["transitions"]["both_adjust"])
    require(sum(row["stable_best_delivered"] for row in cuts.values()) ==
            pooled["transitions"]["common_stable"] - pooled["transitions"]["miss"])
    require(total("available31") == pooled["transitions"]["total"] == 95)
    strict = overlap["both_stable_best"]
    require(strict["counts"] == [matched[w]["loss35"] for w in WIDTHS])
    lower = total("both_prices_best")
    cross = _count(pooled["cross_period"]["cross_quartets"], 95)
    missing = 3*N - total("available31")
    # One training exception removes at most one sheet. A missing test can
    # also affect at most one. Width counts do not count independent subjects.
    def surviving_histories(key):
        return intersection_floor(N, strict[key][0], trained31, N-missing)

    return dict(practices_complete31=trained31, comparable_practice_histories_floor=intersection_floor(N, 31, trained31),
                widths=matched, loss35=total("loss35"), same_practice=total("same_practice"),
                procedure_best=total("procedure_best"), repriced_both_best=total("repriced_both_best"),
                both_prices_best=lower, minimum_distinct_sheets=(lower+2)//3,
                same_period_within31=max(0, lower-cross),
                procedure_best_histories=surviving_histories("affected"),
                procedure_best_all_three_histories=surviving_histories("all_three"))


def published():
    def read(name):
        return json.loads((PUBLIC / name).read_bytes())

    # 3.1's practice count is reported in prose, not its anonymized response table.
    note = (PUBLIC / "MAIN31.zh-CN.md").read_text(encoding="utf-8")
    require("每份经历至少一次练习成功，31 份两次都成功。32 份经历都有三种材料" in note)
    result = bounds(read("main-aggregates.json"), read("three-window-aggregates.json"),
                    read("three-window-tables.json"), read("width-overlap.json"), trained31=31)
    # The dummy seed affects assignment order, demonstration picks and slot IDs, not the jobs.
    design = check_roster(build("3"*64))
    return dict(study="v64-common-practice-lower-bounds", design=design, counts=result)


if __name__ == "__main__":
    print(json.dumps(published(), indent=2, sort_keys=True))
