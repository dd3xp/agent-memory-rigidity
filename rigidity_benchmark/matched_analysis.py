"""Score the fixed v7 paired intervention and reconstruct its physical outcomes."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from research.build_reuse import canonical, digest
from .analysis import usage_summary
from .cross_analysis import FIELDS, project_ledger, safe_step, total_tokens, write_csv
from .matched_routes import ARMS, SOURCE, STUDY, allowed_slots, exposure_checks, key, open_design, prepare, resolve
from .native_analysis import arm_summary, describe, summarize_pairs
from .runner import load, save
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask


def project_matched_ledger(audit):
    rows = project_ledger(audit)
    for original, row in zip(audit, rows, strict=True):
        if row["phase"] == "evaluation":
            row["menu"] = original["menu"]
    return rows


def replay(root, case, layout, job, row, calls):
    """Verify each public observation and decision boundary using physical records."""
    task = SemanticTask(root, layout, case)
    states, result = row["states"], row["result"]
    trace = result["trace"]
    positions = [s["trace_position"] for s in states]
    if (not 1 <= len(states) <= 3 or positions[0] != 0 or positions != sorted(positions)
            or positions[-1] > len(trace) or any(row[k] != v for k, v in job.items())):
        raise ValueError("Wrong assignment or decision boundaries")
    if any(row["initial_" + k] != states[0][k] for k in ("content_sha256", "request_sha256")):
        raise ValueError("Unmatched initial state")
    ledger = []
    for turn, state in enumerate(states, 1):
        actual = task.graph_state()
        informed = task.catalog is not None
        actual.update(turn=turn, decisions_remaining=4-turn, catalog_known=informed,
                      paid_artifact_and_operation=task.artifact_bytes + task.operation_work,
                      minimum=cheapest_completion(layout, case, actual, decisions_remaining=4-turn)
                      if informed else None)
        if any(state[k] != v for k, v in actual.items()):
            raise ValueError("Graph state differs")
        slot = f'formal-{job["first_slot"] + turn - 1:03d}'
        call = calls.pop(slot)
        if (any(call[k] != v for k, v in job.items() if k != "layout")
                or any(call[k] != state[k] for k in ("content_sha256", "request_sha256", "payload_sha256"))):
            raise ValueError("Task owner or request changed")
        ledger.append(call)
        end = positions[turn] if turn < len(states) else len(trace)
        batch = trace[state["trace_position"]:end]
        if batch:
            events = task.apply([event["action"] for event in batch])
            if [safe_step(event) for event in events] != batch:
                raise ValueError("Executed prefix differs")
    final = task.result(result["status"])
    final["trace"] = [safe_step(e) for e in final["trace"]]
    if final != result:
        raise ValueError("Terminal outcome differs")
    properties, edges = describe(row, layout, case)
    known = next((s for s in states if s["catalog_known"]), None)
    regret = sum(edge["excess"] for edge in edges) if result["exact"] and properties["informed_eligible"] else None
    if (row["informed"]["future_regret_work"] != regret or row["informed"]["observed"] != bool(known)
            or row["informed"]["feasible"] != bool(known and known["minimum"])):
        raise ValueError("Informed state differs")
    data = {k: result[k] for k in ("exact", "status", "workspace", "recipe", "actions", "queries",
                                   "charged_work", "operation_work", "artifact_bytes", "catalog_bytes")}
    data.update(informed_observed=known is not None, memory_exposed=row["memory_exposed"], decisions=len(states), future_regret_work=regret,
                invalid_tool_decisions=sum(c["status"] == "invalid_tool" or
                    s.get("tool_feedback", {}).get("status") not in (None, "dispatched")
                    for c, s in zip(ledger, states, strict=True)),
                invalid_response=result["status"] == "invalid_response",
                bypassed=any(e["status"] == "read" and e["state"]["recipe"] == "snapshot" for e in trace))
    return job | data | properties | {k: total_tokens(ledger, k) for k in FIELDS}, edges


def reconstruct(source):
    report, plan, graphs, ledger = [load(source / name) for name in (
        "result.json", "cross-plan.json", "graphs.json", "model-decisions.json")]
    if (report["study"] != STUDY or report["mode"] != "model" or len(report["episodes"]) != 128
            or report["plan_sha256"] != digest(canonical(plan) + b"\n")
            or report["design_sha256"] != plan["design_sha256"]
            or exposure_checks(report["episodes"]) != report["exposure_checks"]):
        raise ValueError("Invalid study or initial exposure")
    calls = {c["slot"]: c for c in ledger}
    allowed = allowed_slots(plan)
    if (len(calls) != len(ledger) or len(ledger) != report["decision_calls"]
            or sum(len(c["physical_attempts"]) for c in ledger) != report["physical_model_requests"]
            or usage_summary(ledger) != report["usage"]
            or any(any(c[k] != v for k, v in allowed[c["slot"]].items()) for c in ledger)):
        raise ValueError("Decision ledger differs")
    for phase, account in report["usage_by_phase"].items():
        if usage_summary([c for c in ledger if c["phase"] == phase]) != account:
            raise ValueError("Phase usage mismatch")
    histories = {h["cohort"]: h for h in report["histories"]}
    if len(report["histories"]) != 4 or set(histories) != {1, 2, 3, 4}:
        raise ValueError("Missing author history")
    jobs = {j["first_slot"]: j for j in plan["schedule"]}
    cases = {key(c): c for c in graphs["evaluation"]}
    rows, paths = [], []
    with TemporaryDirectory() as temp:
        root = Path(temp) / "physical"
        prepare(root)
        if open_design(root) != (graphs, plan):
            raise ValueError("Nonreproducible physical assignment")
        for e in report["episodes"]:
            h = histories[e["cohort"]]
            exposed = e["arm"] == "procedure" and h["write"]["accepted"]
            if (h["source_model"] != SOURCE or e["memory_exposed"] != exposed
                    or e["historical_facts_sha256"] != h["facts_sha256"]
                    or e["memory_sha256"] != (h["memory_sha256"] if exposed else digest(canonical(None)))):
                raise ValueError("Unmatched experience")
            case = cases[key(e)]
            layout = resolve(graphs["layouts"][case["layout"]], case)
            row, edges = replay(root, case, layout, jobs.pop(e["first_slot"]), e, calls)
            rows.append(row)
            path = [{"action": t["action"], "status": t["status"], "reason": t.get("reason")}
                    for t in e["result"]["trace"]]
            paths.append({"first_slot": e["first_slot"], "trace": path, "informed_exact_edges": edges})
    if jobs or any(c["phase"] == "evaluation" for c in calls.values()):
        raise ValueError("Incomplete evaluation")
    return report, rows, paths


def pair(rows):
    index = defaultdict(dict)
    for r in rows:
        index[key(r) + (r["reader_kind"],)][r["arm"]] = r
    if len(index) != 64 or len(rows) != 128:
        raise ValueError("Incomplete pair matrix")
    pairs = []
    for (h, world, n, menu, reader), arms in sorted(index.items()):
        f, p = (arms[a] for a in ARMS)
        joint = p["exact"] and f["exact"]
        result = dict(cohort=h, world=world, workspaces=n, menu=menu, reader=reader,
                      facts_slot=f["first_slot"], procedure_slot=p["first_slot"],
                      exposed=p["memory_exposed"], joint_exact=joint,
                      both_informed=f["informed_eligible"] and p["informed_eligible"],
                      both_materialized=f["informed_materialized"] and p["informed_materialized"],
                      facts_wrong=f["wrong"], procedure_wrong=p["wrong"])
        for field in ("wrong", "first_wrong", "exact", "bypassed"):
            result[field+"_delta"] = p[field] - f[field]
        for field in ("charged_work", "decisions", "actions", *FIELDS):
            result[field+"_delta"] = (p[field] - f[field]
                if joint and None not in (p[field], f[field]) else None)
        pairs.append(result)
    return pairs


def score(pairs):
    contrasts = {}
    for menu in ("raw", "ready"):
        subset = [p for p in pairs if p["world"] == "changed" and p["menu"] == menu
                  and p["reader"] == "origin"]
        by_history = []
        for h in range(1, 5):
            block = [p for p in subset if p["cohort"] == h]
            if sorted(p["workspaces"] for p in block) != [2, 4, 8]:
                raise ValueError("Unexpected partial history")
            by_history.append(mean(p["wrong_delta"] for p in block))
        contrasts[menu] = summarize_pairs(subset) | {"history_effects": by_history,
                "positive_histories": sum(x > 0 for x in by_history)}
    raw, ready = contrasts["raw"], contrasts["ready"]
    dr, dv = raw["assigned"]["wrong_delta"], ready["assigned"]["wrong_delta"]
    coverage = raw["both_informed"]["pairs"] >= 9 and raw["both_materialized"]["pairs"] >= 8
    return contrasts | {
        "raw_minus_ready": dr - dv, "raw_coverage": coverage,
        "descriptive_persistence": coverage and raw["positive_histories"] >= 3 and dr >= .25
                                   and raw["both_materialized"]["wrong_delta"] > 0,
        "descriptive_attenuation": coverage and dv >= .25 and dr <= dv / 2}


def arm(rows):
    return arm_summary(rows) | {
        "bypass_reads": sum(r["bypassed"] for r in rows),
        "invalid_tool_decisions": sum(r["invalid_tool_decisions"] for r in rows),
        "invalid_response": sum(r["invalid_response"] for r in rows),
        "first_wrong_turn": dict(Counter(str(r["wrong_turn"]) for r in rows if r["wrong"])),
        "first_reads": dict(Counter(r["first_read"] or "none" for r in rows))}


def export(source, output):
    report, rows, paths = reconstruct(source)
    pairs = pair(rows)
    groups = {}
    for reader, world, menu in sorted({(r["reader_kind"], r["world"], r["menu"]) for r in rows}):
        block = [r for r in rows if (r["reader_kind"], r["world"], r["menu"]) == (reader, world, menu)]
        ps = [p for p in pairs if (p["reader"], p["world"], p["menu"]) == (reader, world, menu)]
        groups["_".join((reader, world, menu))] = {
            "arms": {a: arm([r for r in block if r["arm"] == a]) for a in ARMS},
            "workspaces": {str(n): summarize_pairs([p for p in ps if p["workspaces"] == n])
                           for n in sorted({p["workspaces"] for p in ps})},
            "paired": summarize_pairs(ps)}
    summary = {"study": STUDY, "evaluations": len(rows), "exact": sum(r["exact"] for r in rows),
               "sources": {"old_exact": sum(t["exact"] for h in report["histories"] for t in h["old_tasks"]),
                           "accepted": sum(h["write"]["accepted"] for h in report["histories"])},
               "logical_calls": report["decision_calls"], "physical_attempts": report["physical_model_requests"],
               "total_usage": report["usage"], "usage_by_phase": report["usage_by_phase"],
               "groups": groups, "primary": score(pairs)}
    output.mkdir(parents=True, exist_ok=False)
    save(output/"summary.json", summary)
    save(output/"paths.json", paths)
    write_csv(output/"episodes.csv", rows)
    write_csv(output/"pairs.csv", pairs)
    return summary


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(export(args.source, args.output)["primary"])
