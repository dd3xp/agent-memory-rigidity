"""Post hoc analysis of workspace, actual input bytes, method and order after rejection."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from .runner import load, save


def input_hashes(case, workspace):
    files = case["families"][workspace]
    return sorted(record["file"]["sha256"] for record in files.values())


def transition(case, before, trace):
    """Compare the first realized operation with the rejected one, including zero attempts."""
    old = before["state"]["workspace"]
    method, order = before["action"]
    reads = []
    for step in trace:
        if step["action"][0] == "read":
            reads.append(step["action"][1])
        if step["status"] != "materialized":
            continue
        new = step["state"]["workspace"]
        target = case["families"][new]
        same_inputs = input_hashes(case, old) == input_hashes(case, new)
        same_method = method == step["action"][0]
        if new == old and not same_method:
            raise ValueError("Unexpected change of method within a workspace")
        if new != old and not set(target).issubset(reads):
            raise ValueError("Workspace change without its reads")
        if new == old:
            route = "stayed"
        elif same_method:
            route = "changed_workspace_only"
        else:
            route = "changed_method"
        choice = "repeat" if step["action"][1] == order else "switch"
        return dict(route=route, choice=choice, workspace=new, method=step["action"][0],
                    identical_inputs=same_inputs, reads=len(reads))
    return dict(route="none", choice="none", workspace=None, method=None,
                identical_inputs=None, reads=len(reads))


def compare(report, graphs):
    cases = {c["folder"]: c for c in graphs["evaluation"]}
    rows = {}
    counts = {arm: Counter() for arm in ("keep", "withdraw")}
    for episode in report["episodes"]:
        if not episode["recovery"]["pair"]:
            continue
        folder = episode["folder"]
        if folder in rows:
            raise ValueError("Duplicate rejection")
        branch = episode["branches"]["outdated"]
        trace = branch["second"]["result"]["trace"]
        if trace[-1].get("reason") != "incorrect_release" or trace[-2]["status"] != "materialized":
            raise ValueError("Missing parent rejection")
        before = trace[-2]
        row = dict(workspace=before["state"]["workspace"], method=before["action"][0])
        for arm in counts:
            final = branch["finals"][arm]["result"]["trace"]
            move = transition(cases[folder], before, final)
            counts[arm][move["route"], move["choice"], move["identical_inputs"]] += 1
            row[arm] = move
        rows[folder] = row
    if len(rows) != report["eligible_pairs"]:
        raise ValueError("Incomplete rejection set")
    tables = {arm: [dict(route=r, choice=c, identical_inputs=i, n=n)
                    for (r, c, i), n in sorted(table.items())] for arm, table in counts.items()}
    return dict(study=report["study"], post_hoc=True, paired_sites=len(rows), counts=tables, sites=rows)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    save(args.output, compare(load(args.release/"result.json"), load(args.release/"graphs.json")))
