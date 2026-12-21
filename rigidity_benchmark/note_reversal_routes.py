"""Audit the submitted orders and the command boundary of all reversal witnesses."""
import csv
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.build_reuse import digest
from .note_reversal import RELEASES, analyze
from .plan_endpoints import terminal_pair
from .runner import load, save
from .selective_graph import METHODS


def boundary(commands, executed, submitted, target):
    """A scheduled order after a missing input is not a successful operation."""
    commands = commands or []
    pair = terminal_pair(commands)
    if not 0 <= executed <= len(commands):
        raise ValueError("Impossible action count")
    if submitted is not None:
        if (pair != submitted or len(commands) != executed or not commands
                or commands[-1] != "publish"):
            raise ValueError("Outcome lacks a terminal submission")
        return "correct_product" if submitted == target else "wrong_product"
    if not any(c.split()[0] in METHODS for c in commands):
        return "no_processing_command"
    if pair is None:
        return "other_unsubmitted_plan"
    return "scheduled_correct" if pair == target else "scheduled_wrong"


def skeleton(commands):
    """Keep every instruction except the final two processing arguments."""
    if (len(commands) < 2 or commands[-1] != "publish"
            or terminal_pair(commands) is None):
        raise ValueError("Require the full submitted plan")
    return (*commands[:-2], commands[-2].split()[0], commands[-1])


def witness(row, records, actions):
    plans = [actions[slot]["commands"] for slot in row["slots"]]
    targets = [row["stable"]]*2 + [row["changed"]]*2
    boundaries = []
    for slot, goal, order, plan in zip(row["slots"], targets, row["products"], plans,
                                       strict=True):
        rec = records[slot]
        if rec["terminal"] != actions[slot]["terminal"]:
            raise ValueError("Terminal status mismatch")
        boundaries.append(boundary(plan, int(rec["executed"]), order, goal))
    if (boundaries[0] == "correct_product"
            or boundaries[1:] != ["correct_product", "correct_product", "wrong_product"]
            or row["products"][3] != row["stable"]):
        raise ValueError("Missing an observed gain or loss to the writer's old product")
    absent = row["products"][0] is None
    same_changed = skeleton(plans[2]) == skeleton(plans[3])
    same_four = not absent and len({skeleton(p) for p in plans}) == 1
    if same_four and not row["common_site_method"]:
        raise ValueError("Route and site diagnostics disagree")
    return dict(writer=row["writer"], panel=row["panel"], width=row["width"],
                slots=row["slots"], products=row["products"], work=row["work"],
                stable_reference=boundaries[0],
                executed=[int(records[k]["executed"]) for k in row["slots"]],
                planned=[len(p or []) for p in plans], changed_only_arguments=same_changed,
                four_only_arguments=same_four, stable_scheduled=terminal_pair(plans[0]))


def trace(root, report):
    data = analyze(root)
    if load(report) != data:
        raise ValueError("Rebuild the release match table first")
    studies = {}
    for version, (name, _, _) in RELEASES.items():
        folder = root/f"release-v{version}-{name}"
        pin = load(folder/"reproduction.json")["inputs"]["actions.json"]
        if digest((folder/"actions.json").read_bytes()) != pin:
            raise ValueError("Unverified actions")
        entries = load(folder/"actions.json")["decisions"]
        actions = {r["slot"]: r for r in entries}
        with (folder/"analysis/decisions.csv").open(encoding="utf8", newline="") as f:
            records = {r["slot"]: r for r in csv.DictReader(f)}
        if set(records) != set(actions) or len(entries) != len(actions):
            raise ValueError("Decisions and actions do not match")
        for label, item in data["studies"].items():
            if int(label.split("-")[0]) != version:
                continue
            cases = [witness(r, records, actions) for r in item["pairs"] if r["forward"]]
            studies[label] = dict(actions_sha256=pin, cases=cases,
                                  stable_reference=dict(Counter(c["stable_reference"] for c in cases)),
                                  changed_only_arguments=sum(c["changed_only_arguments"] for c in cases),
                                  four_only_arguments=sum(c["four_only_arguments"] for c in cases))
    return dict(post_hoc=True, model_calls=0, control_sha256=digest(report.read_bytes()),
                studies=studies)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("releases", type=Path)
    parser.add_argument("control", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, trace(args.releases, args.control))
