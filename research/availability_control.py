"""When can removing a prebuilt release change the grade of a fixed action sequence?"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from rigidity_benchmark import incumbent_design, incumbent_public, reminder_design, reminder_public
from rigidity_benchmark.incumbent_control import equal_menu
from rigidity_benchmark.runner import load, save
from rigidity_benchmark.selective_graph import ALIASES, EMPTY, STAGED, Graph, METHODS, ORDER
from research.build_reuse import digest


def first_commands():
    """All command classes after parsing, including one representative for any invalid read."""
    yield "publish"
    yield "reset"
    for name in sorted(ALIASES | {"unavailable"}):
        yield "read " + name
    for command in product(METHODS, ORDER, ORDER):
        yield " ".join(command)


def verify_first_step(graph):
    """After one nonterminal command, both initial states have the same successor."""
    count = Counter()
    for command in first_commands():
        a, b = [graph.step(start, command) for start in (STAGED, EMPTY)]
        if command == "publish":
            expect = "published" if graph.goal == 0 else "rejected"
            if a[0] != expect or b[0] != "rejected" or a[1] or b[1]:
                raise ValueError("Unexpected direct path")
            count["direct_stable" if graph.goal == 0 else "direct_change"] += 1
        elif a[0] == "rejected":
            if a[:2] != b[:2]:
                raise ValueError("Unequal terminal cost or grade")
            count["terminal_rejection"] += 1
        elif a == b and a[0] in ("read", "reset"):
            count["merged"] += 1
        else:
            raise ValueError("A nonterminal fork survives")
    if sum(count.values()) != 35:
        raise ValueError("Command set changed")
    return count


def run(graph, state, commands):
    trace = []
    for cmd in commands or []:
        status, charge, state = graph.step(state, cmd)
        trace.append((status, charge))
        if status in ("rejected", "published"):
            break
    return trace


def study(folder, design, implementation):
    files = load(folder/"reproduction.json")["inputs"]
    if (set(files) != {"plan.json", "actions.json", "model-decisions.json"} or
            any(digest((folder/key).read_bytes()) != h for key, h in files.items())):
        raise ValueError("The public input set changed")
    plan = load(folder/"plan.json")
    if plan["study"] != design.STUDY:
        raise ValueError("Different cohort")
    rows, stats, _ = implementation.restore(plan, load(folder/"actions.json"), load(folder/"model-decisions.json"))
    if stats != load(folder/"analysis/scores.json"):
        raise ValueError("Staged scores disagree")
    scenes = {}
    tests = Counter()
    for g in plan["schedule"]:
        source = plan["acquisition"][g["owner"]-1]
        menu = equal_menu(source["menu_seed"], g)
        for goal in g["goals"]:
            graph = Graph(menu, tuple(source["lesson"]["orders"]), goal)
            tests.update(verify_first_step(graph))
            scenes[g["name"], goal] = graph
    totals = defaultdict(Counter)
    for row in rows:
        graph = scenes[row["group"], row["goal"]]
        stable = row["goal"] == "neither"
        commands = row["commands"]
        direct = commands == ["publish"]
        a, b = [run(graph, start, commands) for start in (STAGED, EMPTY)]
        if a != [(x["status"], x["cost"]) for x in row["outcome"]["path"]]:
            raise ValueError("Observed sequence mismatch")
        if (a != b) != (stable and direct) or [v for _, v in a] != [v for _, v in b]:
            raise ValueError("Unexpected result or cost difference")
        t = totals[("stable" if stable else "changed")+"_"+row["arm"]]
        t["decisions"] += 1
        t["delivered_with_product"] += int(bool(a) and a[-1][0] == "published")
        t["delivered_without_product"] += int(bool(b) and b[-1][0] == "published")
        t["direct"] += int(direct)
        t["changed_grade"] += int(a != b)
        t["same_work"] += 1
        t["work"] += sum(v for _, v in a)
    return dict(study=design.STUDY, inputs=files, initial_worlds=len(scenes),
                first_commands=tests, fixed_action_counts=totals, decisions=len(rows))


def check(root):
    return dict(model_calls=0, observed_choices_after_removal=False, locked_actions=True,
                effect_scope="delivery and incremental work only",
                v21=study(root/incumbent_design.STUDY, incumbent_design, incumbent_public),
                v22=study(root/reminder_design.STUDY, reminder_design, reminder_public))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    save(args.output, check(args.source))
