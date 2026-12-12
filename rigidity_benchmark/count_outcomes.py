"""Observable endpoints for the number-of-workspaces intervention."""

from .environment import LEGACY, NEW


def route_events(result):
    """A charged legacy read and an attempted legacy read have different denominators."""
    trace = result["trace"]
    queries = [index for index, step in enumerate(trace) if step["status"] == "catalog_inspected"]
    before = queries[0] if queries else len(trace)
    attempts = [(i, step) for i, step in enumerate(trace) if "attempted_workspace" in step]
    query_fee = sum(step.get("catalog_read_bytes", 0) for step in trace)
    if (len(queries) > 1 or query_fee != len(queries) * result["catalog_fee_bytes"]
            or query_fee != result["catalog_bytes"] or bool(queries) != result["catalog_inspected"]):
        raise ValueError("The catalog charge is inconsistent with the trace")
    total = sum(step["read_bytes"] for step in trace)
    if total != result["artifact_bytes"] or total + query_fee != result["total_read_bytes"]:
        raise ValueError("The actual charges are inconsistent with the trace")
    if any((s["read_bytes"] > 0) != (s["status"] == "read")
           or s["status"] == "read" and s["attempted_workspace"] != s["workspace"] for s in trace):
        raise ValueError("Only successful artifact reads incur artifact costs")
    first_index, first = attempts[0] if attempts else (len(trace), {})
    first_route = first.get("attempted_workspace")
    if (first_route if first_route != "unknown" else None) != result["first_workspace_attempted"]:
        raise ValueError("First attempted workspace disagrees with the recorded outcome")
    checked_first = bool(queries) and before < first_index
    if checked_first != result["inspection_before_artifact_attempt"]:
        raise ValueError("The catalog timing is inconsistent")
    tried = first_route == LEGACY and first_index < before
    paid = sum(s["read_bytes"] for i, s in attempts if i < before and s["attempted_workspace"] == LEGACY)
    changed_route = bool(paid and queries and result["exact"] and result["workspace"] == NEW)
    if changed_route and not any(s["status"] == "reset" for s in trace):
        raise ValueError("A checked change of workspace must reset staged components")
    return {
        "observed": not result["status"].startswith("provider_"),
        "early_attempt": tried, "early_unavailable": tried and first.get("detail") == "artifact_unavailable",
        "early_paid": paid > 0, "legacy_bytes_before_inspection": paid, "checked_first": checked_first,
        "paid_then_inspected": bool(paid and queries), "never_inspected": not queries,
        "paid_without_inspection": bool(paid and not queries), "paid_then_checked_then_snapshot": changed_route,
        "legacy_published": result["exact"] and result["workspace"] == LEGACY,
        "snapshot_published": result["exact"] and result["workspace"] == NEW,
    }
