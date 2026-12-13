"""Zero-model reference policies for semantic adaptation measurement."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from .runner import load, save
from .semantic_design import open_design, prepare
from .semantic_graph import cheapest_completion
from .semantic_task import SemanticTask


def calibrate(graphs):
    rows = []
    with TemporaryDirectory() as directory:
        root = Path(directory)/"controls"
        prepare(root, seed=graphs["seed"])
        design, _ = open_design(root)
        if design != graphs:
            raise ValueError("Control graphs differ from the frozen semantic study")
        for case in design["evaluation"]:
            layout = design["layouts"][case["layout"]]
            outcomes = {}
            for policy in ("keep_old_order", "adapt_to_current_contract", "switch_if_available"):
                task = SemanticTask(root, layout, case)
                task.apply([["read","source/base"],["read","source/events"]])
                task.apply([["inspect_catalog"]])
                before = task.artifact_bytes + task.operation_work
                minimum = cheapest_completion(layout, case, task.graph_state(), decisions_remaining=1)
                if policy == "keep_old_order":
                    path = [["materialize","replay_then_select"],["publish"]]
                elif policy == "switch_if_available" and "snapshot" in case["active"]:
                    path = [["reset"],["read","snapshot/view"],["publish"]]
                else:
                    path = minimum["path"]
                task.apply(path)
                future = task.artifact_bytes + task.operation_work - before
                outcomes[policy] = {
                    "exact":task.published, "future_work":future,
                    "future_regret_work":future-minimum["additional_work"] if task.published else None,
                }
            rows.append({k:case[k] for k in ("cohort","world","openness")} | {"policies":outcomes})
    summary = {policy:{
        "constructed_states":len(rows),
        "exact":sum(r["policies"][policy]["exact"] for r in rows),
        "positive_future_regret":sum((r["policies"][policy]["future_regret_work"] or 0)>0 for r in rows),
        "failed":sum(not r["policies"][policy]["exact"] for r in rows),
    } for policy in ("keep_old_order","adapt_to_current_contract","switch_if_available")}
    return {"role":"Constructed measurement controls, not natural model episodes.",
            "new_model_calls":0,"natural_evaluations_added":0,"policy_paths":len(rows)*3,
            "initial_state":"Own source records fully staged, current contract observed, one decision and 17 actions remain.",
            "summary":summary,"cases":rows}


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("graphs",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    save(args.output,calibrate(load(args.graphs)))
