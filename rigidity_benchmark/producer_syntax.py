"""Post-hoc interface check for v25. No live execution, retry or score changes."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import re

from .availability_state import AvailabilityGraph, measure
from .incumbent_control import equal_menu
from .producer_public import details, restore
from .producer_state import states
from .selective_control import target_for
from .selective_graph import METHODS, ORDER, redact
from .split_release import build
from .split_tools import FINAL, answer_for


def paired_order_alias(actions, left):
    """Return one bounded alternative only for a pipe between two literal order names.

    Keep the submitted batch, method and file operands intact. Do not repair other
    syntax, change sequencing, invent a publish or shorten an over-budget answer.
    """
    if not isinstance(actions, list) or not all(type(x) is str for x in actions):
        return None
    try:
        answer_for(FINAL, "execute", {"actions": actions}, left)
    except ValueError:
        pass
    else:
        return None
    alternate = []
    for raw in actions:
        match = re.fullmatch(r"(\S+)\s+(\w+)\s*\|\s*(\w+)", raw.strip())
        if match and match[1] in METHODS and match[2] in ORDER and match[3] in ORDER:
            alternate.append(" ".join(match.groups()))
        else:
            alternate.append(raw)
    try:
        result = answer_for(FINAL, "execute", {"actions": alternate}, left)
    except ValueError:
        return None
    return [" ".join(parts) for parts in result["actions"]]


def branch(public, alternatives):
    """Replace only the specified invalid terminals in a separate list of choices."""
    expected = [r["slot"] for r in public["decisions"] if r["terminal"] == "invalid"]
    if not isinstance(alternatives, dict) or set(alternatives) != set(expected):
        raise ValueError("Every invalid slot needs one explicit branch, including nonmatches")
    decisions = []
    for row in public["decisions"]:
        commands = alternatives.get(row["slot"])
        if commands is None:
            decisions.append(row.copy())
            continue
        if row["terminal"] != "invalid" or row["commands"] is not None or redact(commands) != commands:
            raise ValueError("Expected a finite alternative to a no-action failure")
        if not any(cmd.split()[0] in METHODS for cmd in commands):
            raise ValueError("No possible order separator")
        decisions.append(dict(row, terminal="execute", commands=commands))
    return dict(public, decisions=decisions)


def counts(rows):
    return dict(n=len(rows), delivered=sum(r["delivered"] for r in rows),
                obsolete=sum(r["obsolete"] for r in rows), non_a_obsolete=sum(r["wrong_switch"] for r in rows),
                unpublished=sum(r["product"] == "no_product" for r in rows),
                invalid=sum(r["terminal"] == "invalid" for r in rows), work=sum(r["work"] for r in rows))


def group(rows):
    if len({r["slot"] for r in rows}) != len(rows):
        raise ValueError("Repeated decision")
    out = {}
    for name, subset in (("all", rows),
                         ("stable", [r for r in rows if r["goal"] == "neither"]),
                         ("changed_single", [r for r in rows if r["goal"] != "neither" and r["width"] == 1]),
                         ("changed_multi", [r for r in rows if r["goal"] != "neither" and r["width"] > 1])):
        out[name] = {"total": counts(subset)}
        for field, values in (("view", ("facts", "note")), ("producer", ("a", "b")), ("width", range(1, 5))):
            out[name][field] = {str(val): counts([r for r in subset if r[field] == val]) for val in values}
        pairs = {}
        for r in subset:
            key = (r["group"], r["goal"], r["producer"])
            if r["view"] in pairs.setdefault(key, {}):
                raise ValueError("Repeated presentation")
            pairs[key][r["view"]] = r
        shifts = Counter()
        for pair in pairs.values():
            if set(pair) != {"facts", "note"}:
                raise ValueError("Missing presentation")
            shifts[pair["facts"]["product"] + "_to_" + pair["note"]["product"]] += 1
        out[name]["facts_to_note"] = dict(shifts)
    return out


def compare(plan, public, ledger, alternatives):
    variant = branch(public, alternatives)
    frozen = restore(plan, public, ledger)[0]
    actual = list(details(plan, frozen))
    groups = {g["name"]: g for g in plan["schedule"]}
    rebuilt = []
    for row, item in zip(frozen, variant["decisions"], strict=True):
        if item["slot"] != row["slot"]:
            raise ValueError("Changed slot")
        if alternatives.get(row["slot"]) is None:
            rebuilt.append(row)
            continue
        block = groups[row["group"]]
        owner = plan["acquisition"][block["owner"]-1]
        graph = AvailabilityGraph(equal_menu(owner["menu_seed"], block), owner["lesson"]["orders"], row["goal"])
        try:
            out = graph.evaluate("execute", item["commands"], False)
        finally:
            graph.distance.cache_clear()
        rebuilt.append(dict(row, commands=item["commands"], outcome=out))
    alternate = list(details(plan, rebuilt))
    changes = []
    for original, revised in zip(actual, alternate, strict=True):
        slot = original["slot"]
        if slot != revised["slot"]:
            raise ValueError("Slot reordering")
        if alternatives.get(slot) is None:
            if original != revised:
                raise ValueError("An unchanged decision moved")
            continue
        if original["actions"] or original["work"] or original["terminal"] != "invalid":
            raise ValueError("An original action was discarded")
        changes.append({k: revised[k] for k in ("slot", "history", "width", "view", "producer", "goal",
                                               "work", "product", "route", "wrong_switch")})
    return dict(analysis="post_hoc_grammar_sensitivity", assigned_new_decisions=0,
                strict=group(actual), hypothetical=group(alternate), changed_slots=changes)


def check_files(plan, alternatives):
    """Rebuild synthetic files for each alternate path as an independent graph check."""
    checked = 0
    with TemporaryDirectory() as tmp:
        for block in plan["schedule"]:
            owner = plan["acquisition"][block["owner"]-1]
            old = tuple(owner["lesson"]["orders"])
            for item in block["sequence"]:
                slot = item["slot"]
                cmds = alternatives.get(slot)
                if cmds is None:
                    continue
                if redact(cmds) != cmds:
                    raise ValueError("Only finite commands may enter the simulation")
                target = target_for(old, item["goal"])
                base = build(Path(tmp)/str(checked), owner["heldout"], owner["menu_seed"],
                             "distinct", block["width"], target)
                _, expired, hashes = states(base, old, target, block)
                task = expired[item["arm"].split("_")[1]]
                observed = measure(task, old, block["alternative"], "execute", cmds, hashes)
                graph = AvailabilityGraph(equal_menu(owner["menu_seed"], block), old, item["goal"])
                try:
                    if graph.evaluate("execute", cmds, False) != observed:
                        raise ValueError("File and graph outcomes disagree")
                finally:
                    graph.distance.cache_clear()
                checked += 1
    if checked != sum(v is not None for v in alternatives.values()):
        raise ValueError("An alternative was missed")
    return checked


def load_result(folder):
    def load(name):
        return json.loads((folder/name).read_bytes())
    plan = load("plan.json")
    alternatives = load("separator-branches.json")
    result = compare(plan, load("actions.json"), load("model-decisions.json"), alternatives)
    if check_files(plan, alternatives) != len(result["changed_slots"]):
        raise ValueError("Expected one file reconstruction per branch")
    return result


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    result = load_result(parser.parse_args().folder)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
