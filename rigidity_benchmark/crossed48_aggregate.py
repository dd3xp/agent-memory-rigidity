"""Release-safe totals for the registered two-writer/two-task test."""
from collections import Counter
from .crossed48_design import BLOCKS, STUDY, WIDTHS
from .crossed48_score import summarize


def exposure(rows):
    delivered = [r for r in rows if r["delivered"]]
    return dict(decisions=len(rows), old=sum(r["old"] for r in rows),
                absent=sum(r["absent"] for r in rows), delivered=len(delivered),
                optimal=sum(r["optimal"] for r in delivered),
                delivered_work=sum(r["price"] for r in delivered),
                delivered_regret=sum(r["regret"] for r in delivered),
                all_work=sum(r["price"] for r in rows))


def by_setting(items):
    tasks = [t for item in items for t in item["jobs"]]
    matched = [(v, t["facts"][0]) for t in tasks for v in t["left"]+t["right"]]
    paired = [(v, f) for v, f in matched if v["delivered"] and f["delivered"]]
    work = sum(v["price"]-f["price"] for v, f in paired)
    if work != sum(v["regret"]-f["regret"] for v, f in paired):
        raise ValueError("Different optima within the same job")
    facts = exposure([t["facts"][0] for t in tasks])
    notes = exposure([v for v, _ in matched])
    delta = notes["old"]-4*facts["old"]
    both = [t for t in tasks if all(y["delivered"] for y in t["left"]+t["right"]+t["facts"])]
    equal_job = sum(sum(y["price"] for y in t["left"]+t["right"])-4*t["facts"][0]["price"] for t in both)
    return dict(blocks=len(items), jobs=len(tasks), facts=facts, workflow=notes,
                workflow_minus_facts_old_numerator=delta, old_denominator=len(matched),
                jointly_delivered_comparisons=len(paired), joint_work_difference_sum=work,
                complete_jobs=len(both), complete_work_difference_sum=equal_job,
                complete_work_denominator=4*len(both),
                duplicate_cells=4*len(items), discordant_cells=sum(x["disagreements"] for x in items),
                signs=dict(positive=sum(x["product"] > 0 for x in items),
                           zero=sum(x["product"] == 0 for x in items),
                           negative=sum(x["product"] < 0 for x in items)),
                sum_product=sum(x["product"] for x in items),
                note_squared_mean=mean([x["note_squared"] for x in items]),
                task_squared_mean=mean([x["task_squared"] for x in items]))


def mean(values):
    return sum(values)/len(values) if values else None


def panel(items):
    return {f"{label}_{width}": by_setting([r for r in items if r["changed"] == changed and r["width"] == width])
            for label, changed in (("stable", False), ("repriced", True)) for width in WIDTHS}


def aggregate(plan, report):
    scored = summarize(plan, report)
    entries, groups = scored["enrollment"], scored["groups"]
    eligible = [e for e in entries if e["admitted"]]
    same = [e for e in eligible if e["sham"]]
    writers = Counter(v for e in entries for v in e["wins"])
    valid = sum(sum(e["valid"]) for e in entries)
    enrollment = dict(attempted=BLOCKS, writers=2*BLOCKS, admitted=len(eligible), identical=len(same),
                      distinct=len(eligible)-len(same), evaluations=len(report["rows"]),
                      old_wins_by_writer=[writers[i] for i in range(3)], valid_writes=valid,
                      blocks_incomplete_old=sum(e["wins"] != [2, 2] for e in entries),
                      blocks_missing_write=sum(not all(e["valid"]) for e in entries),
                      blocks_unequal_old_feedback=sum(not e["matched_history"] for e in entries))
    test = scored["registered"]
    changed = [x for x in groups if x["changed"] and not x["sham"]]
    block_totals = Counter()
    for item in changed:
        block_totals[item["owner"]] += item["product"]
    if len(block_totals) != enrollment["distinct"] or len(changed) != 2*len(block_totals):
        raise ValueError("Unbalanced primary")
    totals = list(block_totals.values())
    if (test is None) != (not totals) or (test and test["statistic"] != sum(totals)):
        raise ValueError("Unmatched totals")
    omitted = [sum(totals)-t for t in totals] if len(totals) > 1 else []
    sensitivity = dict(positive=sum(x > 0 for x in totals), negative=sum(x < 0 for x in totals),
                       tied=totals.count(0), leave_one_out_range=[min(omitted), max(omitted)] if omitted else None)
    return dict(study=STUDY, enrollment=enrollment, primary=test, sensitivity=sensitivity,
                all_admitted=panel(groups), distinct=panel([x for x in groups if not x["sham"]]),
                identical=panel([x for x in groups if x["sham"]]))
