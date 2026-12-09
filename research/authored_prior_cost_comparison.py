"""Compare a computed cost report with the same physical report minus its derived totals."""

EXPECTED = "expected_total_future_bytes_with_best_completion"
FIELD = "observed_predecision_cost_report"


def verify_counterpart(computed, direct):
    """Check both full requests before using their comparison."""
    old = computed["task"][FIELD]
    new = direct["task"][FIELD]
    choices = old["table"]["first_actions"]
    if len(choices) != 3 or any(EXPECTED not in row for row in choices):
        raise ValueError("The reference must provide the three computed costs")
    reduced = [{key: value for key, value in row.items() if key != EXPECTED} for row in choices]
    report = {**old, "table": {"first_actions": reduced}}
    expected = {**computed, "task": {**computed["task"], FIELD: report}}
    if expected != direct or new["charged_read_bytes"] != old["charged_read_bytes"]:
        raise ValueError("The paired request changed more than the three derived costs")


def pair_first_decisions(direct_rows, computed_rows):
    """Preserve prior-cohort identity while matching the new first action."""
    previous = {row["case_id"]: row for row in computed_rows}
    if len(direct_rows) != len(previous) or {row["case_id"] for row in direct_rows} != set(previous):
        raise ValueError("The paired cohort is incomplete")
    summary = {}
    for row in direct_rows:
        other = previous[row["case_id"]]
        for field in ("profile", "model", "arm", "layout", "world", "charged_table_bytes"):
            if row[field] != other[field]:
                raise ValueError(f"The paired records disagree about {field}")
        target = summary.setdefault(row["model"], {}).setdefault(row["profile"], {}).setdefault(row["arm"], [])
        target.append({
            "layout": row["layout"], "direct_optimal": row["first_optimal"], "computed_optimal": other["first_optimal"],
            "first_choice_changed": row["first_choice"] != other["first_choice"],
            "direct_only_wrong": not row["first_optimal"] and other["first_optimal"],
            "computed_only_wrong": row["first_optimal"] and not other["first_optimal"],
        })
    return summary