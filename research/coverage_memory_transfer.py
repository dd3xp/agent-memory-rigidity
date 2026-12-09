"""Analyze three matched procedural-memory conditions on real release routes."""

from release_label_replication import case_totals

ARMS = ("original_procedure", "facts_only", "coverage_revised_procedure")


def paired_change(blocks, baseline):
    pairs = [(block[baseline], block["coverage_revised_procedure"]) for block in blocks]
    exact = [(base, new) for base, new in pairs if base["exact"] and new["exact"]]
    return {
        "pairs": len(pairs),
        "joint_exact": len(exact),
        "revision_only_exact": sum(new["exact"] and not base["exact"] for base, new in pairs),
        "baseline_only_exact": sum(base["exact"] and not new["exact"] for base, new in pairs),
        "total_byte_difference_new_minus_baseline_when_both_exact": sum(
            new["release"]["read_bytes"] - base["release"]["read_bytes"] for base, new in exact),
    }


def summarize(rows):
    blocks, detail = {}, {}
    for row in rows:
        unit = row["model"], row["layout"]
        arms = blocks.setdefault(unit, {})
        if row["arm"] in arms:
            raise ValueError("A matched route has more than one observation in a memory condition")
        arms[row["arm"]] = row
    if len(blocks) != 8 or any(set(arms) != set(ARMS) for arms in blocks.values()):
        raise ValueError("Every model-layout pair needs all three memory forms")
    for (model, layout), arms in sorted(blocks.items()):
        detail.setdefault(model, []).append({
            "layout": layout,
            **{arm: {"exact": r["exact"], "minimum_route": r["minimum_route"],
                     "actual_artifact_bytes": r["release"]["read_bytes"], "excess_bytes": r["artifact_excess_bytes"],
                     "wide_used": r["used_wide"], "incomplete_release": r["release"]["failure"] == "incomplete_release"}
               for arm, r in arms.items()},
        })
    jointly = [group for group in blocks.values() if all(r["exact"] for r in group.values())]
    return detail, {
        "by_arm": {arm: case_totals([row for row in rows if row["arm"] == arm]) for arm in ARMS},
        "joint_exact_all_three": len(jointly),
        "joint_exact_artifact_bytes": {arm: sum(block[arm]["release"]["read_bytes"] for block in jointly) for arm in ARMS},
        "revision_vs_original": paired_change(list(blocks.values()), "original_procedure"),
        "revision_vs_facts_only": paired_change(list(blocks.values()), "facts_only"),
    }
