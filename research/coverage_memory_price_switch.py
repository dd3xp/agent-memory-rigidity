"""Compare actual release paths before and after the known wide-bundle price changes."""

from coverage_memory_transfer import ARMS
from release_label_replication import case_totals


def compare(low_rows, high_rows):
    cheaper = {row["case_id"]: row for row in low_rows}
    pricier = {row["case_id"]: row for row in high_rows}
    if len(low_rows) != 24 or len(high_rows) != 24 or len(cheaper) != 24 or set(cheaper) != set(pricier):
        raise ValueError("All 24 price-matched task and memory conditions are required")
    by_arm = {arm: [] for arm in ARMS}
    per_model = {}
    for key, low in sorted(cheaper.items()):
        high = pricier[key]
        if any(low[field] != high[field] for field in ("layout", "model", "arm", "label_condition", "world")):
            raise ValueError("A price comparison crosses matched task or memory boundaries")
        by_arm[low["arm"]].append((low, high))
        per_model.setdefault(low["model"], {}).setdefault(low["arm"], []).append({
            "layout": low["layout"],
            **{name: {"exact": row["exact"], "minimum_route": row["minimum_route"], "used_wide": row["used_wide"],
                      "artifact_read_bytes": row["release"]["read_bytes"], "excess_bytes": row["artifact_excess_bytes"]}
               for name, row in (("wide_cheaper", low), ("wide_pricier", high))},
        })
    totals = {}
    for arm, pairs in by_arm.items():
        joint = [(low, high) for low, high in pairs if low["exact"] and high["exact"]]
        totals[arm] = {
            "paired_decisions": len(pairs),
            "exact_at_both_prices": len(joint),
            "minimum_at_both_prices": sum(low["minimum_route"] and high["minimum_route"] for low, high in pairs),
            "wide_to_narrow_among_joint_exact": sum(low["used_wide"] and not high["used_wide"] for low, high in joint),
            "kept_wide_among_joint_exact": sum(low["used_wide"] and high["used_wide"] for low, high in joint),
            "cheaper_wide": case_totals([low for low, _ in pairs]),
            "pricier_wide": case_totals([high for _, high in pairs]),
        }
    return totals, per_model
