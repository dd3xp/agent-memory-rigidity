"""Post hoc terminal-state analysis of the fixed v6 action graph, without a model."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .cross_analysis import safe_step
from .cross_model import open_design, prepare
from .native_analysis import describe
from .native_tools import STUDY
from .runner import load, save
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask


def inspect_failure(task, episode):
    """Check a possible graph suffix. Never append it to the recorded trajectory."""
    trace = episode["result"]["trace"]
    if episode["result"]["status"] != "decision_budget" or len(episode["states"]) != 3:
        raise ValueError("A non-budget ending needs separate analysis")
    for event in trace:
        if event.get("reason") in ("invalid_action", "invalid_or_duplicate_inspection"):
            task.actions_used += 1
            step = task.record(event["action"], "rejected", reason=event["reason"])
        else:
            step, = task.apply([event["action"]])
        if safe_step(step) != event:
            raise ValueError("Terminal state differs from the frozen trace")
    if task.published:
        raise ValueError("A published result is not a failed task")
    state = task.graph_state()
    phase = state["candidate"]
    if phase == "none":
        phase = "observations_ready" if set(state["coverage"]) >= {"base", "events"} else "incomplete"
    row = {k: episode[k] for k in ("first_slot", "reader_kind", "world", "openness", "cohort", "arm")}
    spent = task.artifact_bytes + task.operation_work + task.catalog_bytes
    if spent != episode["result"]["charged_work"]:
        raise ValueError("Recorded failure work differs")
    row.update(terminal_state=phase, actual_work=spent, catalog_seen=task.catalog is not None)
    best = cheapest_completion(task.layout, task.case, state, decisions_remaining=1)
    if best is not None:
        task.apply(best["path"])
        if (not task.published or task.artifact_bytes + task.operation_work
                + task.catalog_bytes - spent != best["additional_work"]):
            raise ValueError("Simulated suffix is invalid")
    return row | {"oracle_suffix_with_one_extra_decision": best}


def compare(records):
    return {"pairs": len(records),
            **{arm: dict(Counter(r[arm]["outcome"] for r in records))
               for arm in ("facts", "procedure")},
            "wrong_delta_count": sum(r["procedure"]["wrong"] - r["facts"]["wrong"] for r in records)}


def diagnose(source):
    report = load(source / "result.json")
    if report["study"] != STUDY or report["mode"] != "model":
        raise ValueError("Use the verified native study")
    successes = {h["cohort"]: sum(t["exact"] for t in h["old_tasks"]) for h in report["histories"]}
    failures, timings = [], Counter()
    pairs = defaultdict(dict)
    with TemporaryDirectory() as temp:
        root = Path(temp) / "data"
        prepare(root, study=STUDY)
        graphs, plan = open_design(root)
        if graphs != load(source / "graphs.json") or plan != load(source / "cross-plan.json"):
            raise ValueError("Unexpected task graph")
        cases = {(c["cohort"], c["world"], c["openness"]): c for c in graphs["evaluation"]}
        pending = {p["first_slot"]: p for p in plan["schedule"]}
        for e in report["episodes"]:
            if not all(e[k] == v for k, v in pending.pop(e["first_slot"]).items()):
                raise ValueError("Assignment mismatch")
            h, n = e["cohort"], e["openness"]
            case = cases[h, e["world"], n]
            layout = graphs["layouts"][e["layout"]]
            row, _ = describe(e, layout, case)
            if not e["result"]["exact"]:
                failures.append(inspect_failure(SemanticTask(root, layout, case), e))
            if e["reader_kind"] != "origin" or e["world"] != "changed":
                continue
            if row["wrong"]:
                timings[e["arm"], row["wrong_turn"], row["revised_order"], row["recovered_exact"]] += 1
            outcome = ("old" if row["wrong"] else "current" if row["informed_materialized"]
                       else "no_order")
            pairs[h, n][e["arm"]] = {"outcome": outcome, "wrong": row["wrong"],
                                     "first_read": row["first_read_after_info"],
                                     "materialized": row["informed_materialized"]}
        if pending or len(pairs) != 32:
            raise ValueError("Missing paired outcomes")
    by_state = Counter(f["terminal_state"] for f in failures)
    group = lambda condition: compare([v for (h, n), v in pairs.items() if condition(h, n, v)])
    return {
        "study": STUDY, "model_calls": 0, "scope": "post hoc, no rescoring, one extra oracle turn only",
        "failures": len(failures), "terminal_states": dict(by_state),
        "oracle_feasible": sum(f["oracle_suffix_with_one_extra_decision"] is not None for f in failures),
        "changed_author_pairs": {
            "two_previous_successes": group(lambda h, n, v: successes[h] == 2),
            "fewer_than_two": group(lambda h, n, v: successes[h] < 2),
            "both_read_source_first": group(lambda h, n, v: all(r["first_read"] == "source" for r in v.values())),
            "both_apply_order": group(lambda h, n, v: all(r["materialized"] for r in v.values())),
            "just_one_applies": group(lambda h, n, v: sum(r["materialized"] for r in v.values()) == 1),
            "neither_applies": group(lambda h, n, v: not any(r["materialized"] for r in v.values())),
        },
        "changed_author_first_wrong_turn": [
            {"arm": k[0], "turn": k[1], "revised": k[2], "recovered": k[3], "count": count}
            for k, count in sorted(timings.items())],
        "terminal_paths": failures,
    }


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, diagnose(args.source))
