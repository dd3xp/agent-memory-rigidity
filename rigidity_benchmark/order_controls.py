"""Post-hoc, model-free checks. They never change the frozen scores."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from .cross_model import prepare, open_design
from .native_tools import STUDY
from .runner import load, save
from .semantic_design import RECIPE
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask


def route_menu(root, layout, case):
    """Compare available strategies after inspection, without counting read permutations."""
    routes = []
    for family in case["active"]:
        task = SemanticTask(root, layout, case)
        task.apply([["inspect_catalog"]])
        restricted = case | {"active": [family]}
        best = cheapest_completion(layout, restricted, task.graph_state(), decisions_remaining=2)
        if not best:
            raise ValueError("Infeasible workspace")
        task.apply(best["path"])
        cost = task.artifact_bytes + task.operation_work
        if not task.published or task.workspace != family or best["additional_work"] != cost:
            raise ValueError("Shortest route failed actual task verification")
        routes.append({"workspace": family, "work": cost, "actions": best["actions"],
                       "requires_order": any(step[0] == "materialize" for step in best["path"])})
    best_cost = min(row["work"] for row in routes)
    return {"workspaces": len(routes), "minimum_after_catalog": best_cost,
            "minimizers": [r["workspace"] for r in routes if r["work"] == best_cost],
            "within_ten_percent": sum(10 * r["work"] <= 11 * best_cost for r in routes),
            "routes_requiring_order": sum(r["requires_order"] for r in routes),
            "source_premium": next(r["work"] for r in routes if r["workspace"] == "source") - best_cost,
            "workspace_minima": routes}


def fixed_batch_swap(root, layout, case, episode):
    """Change only one charged operation before an immediate rejected publication.

    Compare the actually executed prefix and this adjacent publish inside its
    original decision. Do not generate missing actions or impute any response.
    """
    states = episode["states"]
    trace = episode["result"]["trace"]
    known = next((s for s in states if s["catalog_known"] and s["minimum"]), None)
    if not known:
        return None
    correct = RECIPE[case["contract"]]
    index = next((i for i, t in enumerate(trace) if i >= known["trace_position"]
                  and t["status"] == "materialized" and t["action"][1] != correct), None)
    if index is None:
        return None
    turn = max(i for i, s in enumerate(states) if s["trace_position"] <= index)
    end = states[turn+1]["trace_position"] if turn+1 < len(states) else len(trace)
    item = {k: episode[k] for k in ("first_slot", "cohort", "reader_kind", "world", "arm", "openness")}
    item.update(turn=turn+1, changed_index=index, observed_order=trace[index]["action"][1],
                corrected_order=correct, actual_exact=episode["result"]["exact"])
    if index+2 != end or trace[index+1].get("reason") != "incorrect_release":
        return item | {"eligible": False}
    # Reconstruct an identical pre-error state on both branches.
    branches = []
    for recipe in (trace[index]["action"][1], correct):
        task = SemanticTask(root, layout, case)
        for event in trace[:index]:
            if event["status"] == "rejected" and event.get("reason") == "invalid_action":
                task.actions_used += 1
            else:
                task.apply([event["action"]])
            if task.observation() != event["state"]:
                raise ValueError("Physical state before swap differs")
        task.apply([["materialize", recipe], ["publish"]])
        branches.append(task)
    actual, swapped = branches
    if (actual.observation() != trace[index+1]["state"] or actual.published or not swapped.published
            or actual.actions_used != swapped.actions_used or actual.workspace != swapped.workspace
            or actual.staged != swapped.staged):
        raise ValueError("One-operation substitution not supported")
    work = actual.artifact_bytes + actual.operation_work + actual.catalog_bytes
    if work != swapped.artifact_bytes + swapped.operation_work + swapped.catalog_bytes:
        raise ValueError("Operation changed the charge")
    return item | {"eligible": True, "swapped_exact_in_same_decision": True,
                   "work_through_rejection": work,
                   "actual_followup_work": episode["result"]["charged_work"] - work,
                   "actual_followup_decisions": len(states)-turn-1}


def behavior_bin(known, declared, first_order_correct, recovered, budget_for_correction):
    """Prospective diagnostic on *observable* outputs, never inferred hidden knowledge."""
    if not known:
        return "no_contract_receipt"
    if first_order_correct is None:
        return "order_bypassed_or_unobserved"
    if first_order_correct:
        return "applied_current_order"
    if declared is None:
        return "wrong_order_readback_unmeasured"
    if not declared:
        return "readback_and_order_wrong"
    if recovered:
        return "correct_readback_wrong_order_recovered"
    return ("correct_readback_wrong_order_no_budget" if not budget_for_correction
            else "correct_readback_wrong_order_unrecovered")


def diagnostic_fixtures(root, layout, case):
    """Verify distinguishing traces on a real held-out graph without model calls."""
    if case["world"] != "changed" or case["openness"] != 1:
        raise ValueError("Diagnostic fixtures require the changed single-source workspace")
    old = [["read", "source/base"], ["read", "source/events"],
           ["materialize", "replay_then_select"], ["publish"]]
    repair = [["materialize", "select_then_replay"], ["publish"]]
    inspect = [["inspect_catalog"]]
    scenarios = [
        ("no_contract_receipt", None, [old, repair]),
        ("readback_and_order_wrong", False, [inspect, old, repair]),
        ("correct_readback_wrong_order_recovered", True, [inspect, old, repair]),
        ("correct_readback_wrong_order_no_budget", True, [inspect, old[:2], old[2:]]),
        ("applied_current_order", True, [inspect, old[:2]+repair]),
    ]
    rows = []
    for label, readback_correct, decisions in scenarios:
        task = SemanticTask(root, layout, case)
        record = None
        for turn, batch in enumerate(decisions, 1):
            observed = task.catalog is not None
            for event in task.apply(batch):
                if record is None and event["status"] == "materialized":
                    correct = event["action"][1] == RECIPE[case["contract"]]
                    record = observed, correct, turn < 3
        known, correct, budget = record
        actual = behavior_bin(known, readback_correct, correct, task.published, budget)
        if actual != label:
            raise ValueError("Mechanism classifier did not recover the constructed scenario")
        rows.append({"label": label, "synthetic_readback_correct": readback_correct,
                     "work": task.result("decision_budget")["charged_work"],
                     "exact": task.published, "decisions": len(decisions),
                     "trace": [s["action"] for s in task.trail]})
    return rows


def controls(source, report=None):
    """No post-hoc transformations enter the preregistered estimator."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "physical"
        plan = prepare(root, study=STUDY)
        graphs, _ = open_design(root)
        if plan != load(source / "cross-plan.json") or graphs != load(source / "graphs.json"):
            raise ValueError("Incorrect physical fixtures")
        cases = {(c["cohort"], c["world"], c["openness"]): c for c in graphs["evaluation"]}
        menus, examples = {}, []
        for case in cases.values():
            layout = graphs["layouts"][case["layout"]]
            menu = route_menu(root, layout, case)
            if menu != menus.setdefault(str(case["openness"]), menu):
                raise ValueError("Matched route costs differ")
            if case["world"] == "changed" and case["openness"] == 1:
                examples.append(diagnostic_fixtures(root, layout, case))
        if len(examples) != 8 or any(group != examples[0] for group in examples):
            raise ValueError("Diagnostic traces differ across histories")
        result = {"study": STUDY, "model_calls": 0, "route_menus_after_inspection": menus,
                  "case_layouts": len(cases), "verified_workspace_paths": sum(c["openness"] for c in cases.values()),
                  "synthetic_history_count": len(examples), "synthetic_cases_per_history": len(examples[0]),
                  "synthetic_witnesses": examples[0], "natural_readback_measured": False}
        if report is not None:
            swaps = []
            for e in report["episodes"]:
                case = cases[e["cohort"], e["world"], e["openness"]]
                item = fixed_batch_swap(root, graphs["layouts"][e["layout"]], case, e)
                if item is not None:
                    swaps.append(item)
            eligible = [s for s in swaps if s["eligible"]]
            result.update(
                natural_assigned=len(report["episodes"]), informed_wrong_episodes=len(swaps),
                eligible_immediate_publish=len(eligible), one_command_substitutions=swaps,
                eligible_by_reader_world_arm=dict(Counter(
                    "/".join(s[k] for k in ("reader_kind", "world", "arm")) for s in eligible)),
                actual_followup_work=sum(s["actual_followup_work"] for s in eligible),
                actual_followup_decisions=sum(s["actual_followup_decisions"] for s in eligible))
        return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--include-outcomes", action="store_true")
    args = parser.parse_args()
    report = load(args.source / "result.json") if args.include_outcomes else None
    save(args.output, controls(args.source, report))
