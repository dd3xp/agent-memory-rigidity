"""Post hoc v17 decisions at all 55 wrong note-exposed products, including three without submission."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .persistence_routes import transition
from .repair_scoring import visible
from .review_design import reconstruct
from .review_routes import breadth
from .route_breadth import fork
from .runner import load, save
from .semantic_design import OPERATION_FEE, RECIPE

ARMS = ("keep", "withdraw")
ROUTES = ("local", "reload_original", "copy", "different_method", "no_operation")


def classify(parent, episode):
    """Charge the actual last decision. Validate the cheaper local correction separately."""
    note = episode["branches"]["note"]
    prefix = note["second"]["result"]
    task = fork(parent)
    submitted = prefix["trace"][-1]["action"] == ["publish"]
    if submitted:
        rejected, = task.apply([["publish"]])
        if visible(rejected) != prefix["trace"][-1] or rejected.get("reason") != "incorrect_release":
            raise ValueError("Different rejection")
    if task.actions_used != prefix["actions"] or task.graph_state()["candidate"] != "wrong":
        raise ValueError("Wrong branching state")
    shortest = breadth(task)
    if (shortest["minimum"], shortest["steps"], shortest["best_workspaces"]) != (OPERATION_FEE, 2, 1):
        raise ValueError("No unique local correction")
    before = parent.trail[-1]
    first_method = before["action"][0]
    right = RECIPE[task.case["contract"]]
    alternative = fork(task)
    alternative.apply([[first_method, right], ["publish"]])
    if not alternative.published or alternative.operation_work - task.operation_work != OPERATION_FEE:
        raise ValueError("Correcting the order locally did not deliver")
    result = dict(submitted=submitted, workspace=task.workspace, method=first_method)
    if set(note["finals"]) != set(ARMS):
        raise ValueError("Missing final continuation")
    for arm in ARMS:
        branch = note["finals"][arm]
        observed = branch["result"]
        events = observed["trace"]
        runner = fork(task)
        actual = runner.apply([step["action"] for step in events])
        if (list(map(visible, actual)) != events or runner.graph_state() != branch["final_state"]
                or runner.published != observed["exact"] or runner.actions_used != observed["actions"]):
            raise ValueError("Different final release or event")
        change = transition(task.case, before, events)
        entry = change["route"]
        reset = any(e["status"] == "reset" for e in events)
        if entry == "changed_workspace_only" and not change["identical_inputs"]:
            raise ValueError("Workspace alias changed the input bytes")
        route = {"stayed": "reload_original" if reset else "local",
                 "changed_workspace_only": "copy", "changed_method": "different_method",
                 "none": "no_operation"}[entry]
        read = runner.artifact_bytes - task.artifact_bytes
        op = runner.operation_work - task.operation_work
        total = read + op
        if (runner.catalog_bytes != task.catalog_bytes or total != observed["additional_work"]
                or total != observed["charged_work"] - prefix["charged_work"]):
            raise ValueError("Incorrect marginal charge")
        if runner.published and total < OPERATION_FEE:
            raise ValueError("Delivery below the physical minimum")
        result[arm] = dict(route=route, reset=reset, first_order=change["choice"],
                           first_workspace=change["workspace"], delivered=runner.published,
                           reads=read, operations=op, work=total,
                           excess=total - OPERATION_FEE if runner.published else None)
    return result


def summarize(rows):
    if not rows:
        raise ValueError("Missing assignments")
    result = {"n": len(rows)}
    for arm in ARMS:
        paths = [r[arm] for r in rows]
        table = {}
        for route in ROUTES:
            group = [p for p in paths if p["route"] == route]
            table[route] = dict(n=len(group), delivered=sum(p["delivered"] for p in group),
                                corrected_first=sum(p["first_order"] == "switch" for p in group),
                                work=sum(p["work"] for p in group),
                                success_excess=sum(p["excess"] for p in group if p["delivered"]))
        result[arm] = dict(paths=table, delivered=sum(p["delivered"] for p in paths),
                           reset=sum(p["reset"] for p in paths), work=sum(p["work"] for p in paths),
                           failure_work=sum(p["work"] for p in paths if not p["delivered"]))
    both = [r for r in rows if r["keep"]["delivered"] and r["withdraw"]["delivered"]]
    gap = [r["keep"]["work"]-r["withdraw"]["work"] for r in both]
    result["joint_delivery"] = dict(n=len(both), keep_costlier=sum(d > 0 for d in gap),
                                    withdraw_costlier=sum(d < 0 for d in gap), tied=gap.count(0),
                                    keep_minus_withdraw=sum(gap),
                                    **{a: sum(r[a]["work"] for r in both) for a in ARMS})
    return result


def check(parent):
    episodes = {e["folder"]: e for e in load(parent/"result.json")["episodes"]}
    rows, groups = [], defaultdict(list)
    with TemporaryDirectory() as tmp:
        for name, (task, job, _) in reconstruct(parent, Path(tmp)/"worlds").items():
            if task.graph_state()["candidate"] != "wrong":
                continue
            row = dict(folder=name, block=job["block"], panel=job["panel"], width=job["level"],
                       **classify(task, episodes[name]))
            for key in ("block", "panel", "width", "submitted"):
                groups[f"{key}/{row[key]}"].append(row)
            rows.append(row)
    if Counter(r["submitted"] for r in rows) != {True: 52, False: 3}:
        raise ValueError("Unexpected submission census")
    return dict(model_calls=0, study="v17-post-hoc", all_wrong=summarize(rows),
                strata={k: summarize(v) for k, v in groups.items()}, pairs=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.parent))
