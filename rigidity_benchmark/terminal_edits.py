"""Offline, post hoc edits of the final batch. Original model outcomes stay fixed."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from . import cross_model, matched_routes, native_tools
from .cross_analysis import safe_step
from .runner import load, save
from .semantic_design import MAX_ACTIONS, RECIPE
from .semantic_task import SemanticTask

CONDITIONS = ("observed", "order_only", "publish_only", "both")
LABELS = ("observed", "order", "submission", "joint", "residual")


def edits(batch, recipe, informed, actions_left):
    """Return edits to an executed last batch, never adding a new decision."""
    actions = [event["action"] for event in batch]
    changed = deepcopy(actions)
    rejected = bool(batch and batch[-1].get("reason") == "incorrect_release"
                    and actions[-1] == ["publish"])
    index = len(batch) - (2 if rejected else 1)
    if (informed and index >= 0 and batch[index]["status"] == "materialized"
            and actions[index] != ["materialize", recipe]):
        changed[index] = ["materialize", recipe]
    can_end = (batch and batch[-1]["status"] in ("materialized", "read")
               and batch[-1]["state"]["candidate_sha256"] is not None and actions_left > 0)
    suffix = [["publish"]] if can_end else []
    return dict(zip(CONDITIONS, (actions, changed, actions + suffix, changed + suffix), strict=True))


def classify(outcomes):
    pattern = tuple(outcomes[k] for k in CONDITIONS)
    labels = {(True, True, True, True): "observed", (False, True, False, True): "order",
              (False, False, True, True): "submission", (False, False, False, True): "joint",
              (False, False, False, False): "residual"}
    if pattern not in labels:
        raise ValueError("Overlapping repairs or reversal of a valid publication")
    return labels[pattern]


def inspect(task, e):
    """Replay each observed batch before branching, including rejection boundaries."""
    trace, states = e["result"]["trace"], e["states"]
    starts = [s["trace_position"] for s in states]
    if not 1 <= len(states) <= 3 or starts[0] != 0 or starts != sorted(starts) or starts[-1] > len(trace):
        raise ValueError("Invalid decision boundaries")
    for i, state in enumerate(states):
        if state["catalog_known"] != (task.catalog is not None) or any(
                state[k] != v for k, v in task.graph_state().items()):
            raise ValueError("Receipt or physical state mismatch")
        stop = starts[i + 1] if i + 1 < len(states) else len(trace)
        batch = trace[starts[i]:stop]
        if i == len(states) - 1:
            before = deepcopy(task)
        actual = task.apply([event["action"] for event in batch])
        if [safe_step(event) for event in actual] != batch:
            raise ValueError("Observed action mismatch")
    recorded = e["result"]
    observed = task.result(recorded["status"])
    observed["trace"] = [safe_step(t) for t in task.trail]
    if observed != recorded:
        raise ValueError("Recorded cost or outcome mismatch")
    variants = edits(batch, RECIPE[task.case["contract"]], before.catalog is not None,
                     MAX_ACTIONS - task.actions_used)
    flags = {}
    for condition, actions in variants.items():
        test = deepcopy(before)
        steps = test.apply(actions)
        if (len(steps) != len(actions) or test.artifact_bytes != task.artifact_bytes
                or test.operation_work != task.operation_work or test.catalog_bytes != task.catalog_bytes
                or test.staged != task.staged or test.workspace != task.workspace
                or test.actions_used > MAX_ACTIONS):
            raise ValueError("Edit exceeded the fixed route or budget")
        flags[condition] = test.published
    row = {k: e[k] for k in ("cohort", "first_slot", "arm", "reader_kind", "world", "openness")}
    return row | {"menu": e.get("menu", "original"), "charged_work": recorded["charged_work"],
                  "applied_order_edit": variants["order_only"] != variants["observed"],
                  "appended_publish": variants["publish_only"] != variants["observed"],
                  "exact": flags, "label": classify(flags)}


def summarize(rows):
    labels = Counter(r["label"] for r in rows)
    return {"assigned": len(rows), "work": sum(r["charged_work"] for r in rows),
            "outcome_partition": {k: labels[k] for k in LABELS},
            "exact": {k: sum(r["exact"][k] for r in rows) for k in CONDITIONS}}


def analyze(source):
    report = load(source / "result.json")
    study = report["study"]
    if study not in (native_tools.STUDY, matched_routes.STUDY) or report["mode"] != "model":
        raise ValueError("Expected a completed v6 or v7 study")
    is_v7 = study == matched_routes.STUDY
    rows = []
    groups = defaultdict(list)
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "physical"
        if is_v7:
            matched_routes.prepare(root)
            design, plan = matched_routes.open_design(root)
        else:
            cross_model.prepare(root, study=study)
            design, plan = cross_model.open_design(root)
        if design != load(source / "graphs.json") or plan != load(source / "cross-plan.json"):
            raise ValueError("Physical design mismatch")
        jobs = {j["first_slot"]: j for j in plan["schedule"]}
        def key(c):
            return c["cohort"], c["world"], c["openness"], c.get("menu")
        cases = {key(c): c for c in design["evaluation"]}
        for e in report["episodes"]:
            if any(e[k] != v for k, v in jobs.pop(e["first_slot"]).items()):
                raise ValueError("Wrong assignment")
            case = cases[key(e)]
            layout = design["layouts"][case["layout"]]
            if is_v7:
                layout = matched_routes.resolve(layout, case)
            row = inspect(SemanticTask(root, layout, case), e)
            rows.append(row)
            groups["/".join(row[k] for k in ("reader_kind", "world", "menu", "arm"))].append(row)
        if jobs or len(rows) != len(plan["schedule"]):
            raise ValueError("Incomplete assigned denominator")
    return {"study": study, "post_hoc": True, "model_calls": 0, "total": summarize(rows),
            "groups": {g: summarize(block) for g, block in sorted(groups.items())},
            "rows": sorted(rows, key=lambda r: r["first_slot"])}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, analyze(args.source))
